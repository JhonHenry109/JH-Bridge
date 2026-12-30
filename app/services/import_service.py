"""Serviço de importação: pré-visualização, duplicidade, mapeamento, quarentena e registro."""
from __future__ import annotations

from pathlib import Path

from app.core.db import Database
from app.core.money import parse_date
from app.importers.detectors import (
    ImportErrorSafe, TableData, check_file_size, detect_kind, file_sha256,
    read_csv, read_pdf, read_xlsx,
)
from app.importers.photo import MAX_TEXT, PhotoScan, amounts
from app.importers.mapping import map_row, suggest_mapping
from app.models.entities import Entry
from app.repositories.repo import (
    DocumentRepo, EntryRepo, ImportRepo, MiscRepo, ReviewRepo, StagingRepo,
)


class ImportService:
    def __init__(self, db: Database):
        self.db = db
        self.entries = EntryRepo(db)
        self.docs = DocumentRepo(db)
        self.reviews = ReviewRepo(db)
        self.imports = ImportRepo(db)
        self.staging = StagingRepo(db)
        self.misc = MiscRepo(db)

    # ------------------------------------------------------------------
    def preview(self, business_id: int, path: str | Path, sheet: str | None = None) -> dict:
        """Lê o arquivo e devolve prévia + mapeamento sugerido. Não grava nada."""
        path = Path(path)
        kind = detect_kind(path)
        if not kind or kind not in {"csv", "xlsx", "pdf"}:
            raise ImportErrorSafe("Formato não suportado nesta versão. Use CSV, XLSX ou PDF textual.")
        check_file_size(path)
        sha = file_sha256(path)
        existing = self.docs.find_by_hash(business_id, sha)
        out: dict = {
            "path": str(path), "filename": path.name, "kind": kind, "sha256": sha,
            "size_bytes": path.stat().st_size,
            "duplicate_of": [dict(r) for r in existing],
        }
        if kind == "pdf":
            pdf = read_pdf(path)
            out["pdf"] = {
                "pages": len(pdf.pages),
                "has_text": pdf.has_text,
                "candidate_values": pdf.candidate_values[:100],
                "candidate_count": len(pdf.candidate_values),
                "references": pdf.references,
                "preview_text": "\n\n".join(
                    f"--- Página {p['page']} ---\n{p['text'][:3000]}" for p in pdf.pages[:5]
                ),
            }
            out["warnings"] = pdf.warnings
            return out
        if kind == "csv":
            table = read_csv(path)
        else:
            table = read_xlsx(path, sheet_name=sheet)
        mapping, scores = suggest_mapping(table.headers)
        out["table"] = {
            "headers": table.headers, "rows": table.rows[:200], "all_rows": table.rows, "row_count": table.row_count,
            "sheet": table.sheet, "sheet_names": table.sheet_names,
            "encoding": table.encoding, "delimiter": table.delimiter,
            "warnings": table.warnings,
        }
        out["suggested_mapping"] = mapping
        out["mapping_scores"] = scores
        out["warnings"] = table.warnings
        return out

    # ------------------------------------------------------------------
    def _find_existing_duplicate(self, business_id: int, entry: Entry) -> bool:
        return self.entries.exists_duplicate(entry)

    def integration_preview(self, business_id: int, table: TableData, mapping: dict, options: dict) -> dict:
        """Antes de confirmar: quantos registros, possíveis correspondências, duplicidades e totais."""
        incoming = 0
        matched = 0
        identical = 0
        ambiguous = 0
        invalid = 0
        total_incoming = 0
        existing_all = self.entries.list(business_id)
        by_ref: dict[tuple, int] = {}
        by_key: dict[tuple, int] = {}
        for e in existing_all:
            if e.reference_id:
                by_ref[(e.reference_id, e.entry_type)] = by_ref.get((e.reference_id, e.entry_type), 0) + 1
            key = (e.entry_date, e.amount_cents, e.description.strip().lower(), e.entry_type)
            by_key[key] = by_key.get(key, 0) + 1
        seen_in_file: set = set()
        for row in table.rows:
            raw = {h: (row[i] if i < len(row) else "") for i, h in enumerate(table.headers)}
            mapped = map_row(raw, mapping, options)
            if not mapped["ok"]:
                invalid += 1
                continue
            d = mapped["data"]
            incoming += 1
            total_incoming += int(d["amount_cents"] or 0)
            key = (d["entry_date"], d["amount_cents"], (d["description"] or "").strip().lower(), d["entry_type"])
            refkey = (d["reference_id"], d["entry_type"]) if d["reference_id"] else None
            if (refkey and refkey in by_ref) or key in by_key:
                identical += 1
            elif refkey and (by_ref.get(refkey, 0) > 0 or by_key.get(key, 0) > 0):
                ambiguous += 1
            elif key in seen_in_file:
                identical += 1
            if key in seen_in_file:
                ambiguous += 0
            seen_in_file.add(key)
            if refkey and (refkey not in by_ref) and sum(1 for e in existing_all if e.amount_cents == d["amount_cents"]) > 0:
                matched += 1
        return {
            "rows_total": table.row_count,
            "incoming_valid": incoming,
            "invalid_rows": invalid,
            "identical_or_duplicate": identical,
            "possible_matches": matched,
            "ambiguous": ambiguous,
            "unmatched": incoming - identical - matched,
            "total_incoming_cents": total_incoming,
            "existing_entries": len(existing_all),
            "note": ("Prévia: nada foi gravado. Correspondências usam identificador ou data+valor+descrição. "
                     "Revise antes de confirmar."),
        }

    @staticmethod
    def _progress(progress_cb, message: str) -> None:
        if progress_cb is None:
            return
        try:
            progress_cb(message)
        except Exception:
            pass

    def import_table(
        self,
        business_id: int,
        path: str | Path,
        mapping: dict,
        options: dict,
        sheet: str | None = None,
        save_mapping_name: str | None = None,
        progress_cb=None,
    ) -> dict:
        """Importa CSV/XLSX em uma única transação: qualquer falha desfaz tudo."""
        with self.db.transaction(immediate=True):
            return self._import_table_locked(
                business_id, path, mapping, options, sheet, save_mapping_name, progress_cb
            )

    def _import_table_locked(
        self,
        business_id: int,
        path: str | Path,
        mapping: dict,
        options: dict,
        sheet: str | None = None,
        save_mapping_name: str | None = None,
        progress_cb=None,
    ) -> dict:
        path = Path(path)
        kind = detect_kind(path)
        if kind not in {"csv", "xlsx"}:
            raise ImportErrorSafe("Este arquivo não é uma tabela CSV/XLSX.")
        check_file_size(path)
        sha = file_sha256(path)

        if not mapping.get("date") or not mapping.get("amount"):
            raise ImportErrorSafe("Mapeie ao menos a coluna de Data e a coluna de Valor.")

        # 1) arquivo idêntico já importado -> não duplicar registros
        existing = self.docs.find_by_hash(business_id, sha)
        if existing:
            prev = existing[-1]
            self.reviews.create_if_new(
                business_id, "arquivo_duplicado",
                f"Arquivo idêntico já importado: {path.name}",
                f"documento #{prev['id']} ({prev['filename']}, importado em {prev['imported_at']})",
                document_id=prev["id"],
                found=f"O arquivo “{path.name}” tem o mesmo conteúdo (SHA-256 {sha[:12]}…) do documento já importado em {prev['imported_at']}.",
                why="Importar de novo criaria lançamentos repetidos e distorceria faturamento, custos e caixa.",
                possible_causes="O mesmo arquivo foi copiado com outro nome ou a pasta foi importada duas vezes.",
                impact="Nenhum: os lançamentos não foram duplicados.",
                what_to_check="Confirme se a importação anterior já contém os dados. Se o arquivo mudou, salve uma nova versão.",
                impact_level="baixo",
            )
            return {"status": "duplicado", "inserted": 0, "duplicate_file": True, "previous_document_id": prev["id"],
                    "message": f"Este arquivo já foi importado em {prev['imported_at']} (documento #{prev['id']}). Nada foi duplicado."}

        if kind == "csv":
            table = read_csv(path)
        else:
            table = read_xlsx(path, sheet_name=sheet)
        if not table.headers:
            raise ImportErrorSafe("A tabela não tem cabeçalho.")

        total_rows = table.row_count
        doc_id = self.docs.create(
            business_id, path.name, sha, path.stat().st_size, kind, "fonte", str(path),
            status="analisado", meta={"sheet": table.sheet, "rows": total_rows, "encoding": table.encoding,
                                       "delimiter": table.delimiter},
        )
        mapping_id = None
        if save_mapping_name:
            mapping_id = self.imports.save_mapping(
                business_id, save_mapping_name, options.get("entry_type", "venda"), kind, mapping
            )
        self._progress(progress_cb, f"Conferindo {total_rows} linha(s) de {path.name}…")

        to_insert: list[Entry] = []
        seen_ref: dict[tuple, int] = {}
        seen_key: dict[tuple, int] = {}
        skipped_duplicates = 0
        invalid_rows = 0
        ambiguous_dates = 0
        summary_rows = 0
        review_items_created = 0
        category_terms = options.get("type_terms") or {}
        period_start = options.get("period_start")
        period_end = options.get("period_end")

        # soma corrida para conferir linhas de total declaradas
        running_sum = 0
        for idx, row in enumerate(table.rows, start=2):
            raw = {h: (row[i] if i < len(row) else "") for i, h in enumerate(table.headers)}
            mapped = map_row(raw, mapping, options)
            if not mapped["ok"]:
                invalid_rows += 1
                errors = mapped["errors"]
                reason = "; ".join(errors)
                self.staging.add(business_id, doc_id, idx, None,
                                 {"raw": raw, "errors": errors, "mapping": mapping}, reason=reason)
                cat = "data_invalida" if any("Data" in e for e in errors) else (
                    "valor_divergente" if any("Valor" in e for e in errors) else "campo_ausente")
                if review_items_created < 30:
                    self.reviews.create_if_new(
                        business_id, cat, f"Linha {idx} não importada: {errors[0]}", f"{path.name}, linha {idx}",
                        document_id=doc_id,
                        found=f"Linha {idx} de “{path.name}”: {reason}",
                        why="A linha não pôde ser transformada em lançamento. Ela ficou separada para revisão e não entra nos indicadores.",
                        possible_causes="Campo vazio, formato diferente do esperado ou data impossível.",
                        impact="A linha ficou fora dos totais até ser corrigida.",
                        what_to_check="Confira a linha no arquivo original e corrija o dado ou registre manualmente.",
                        impact_level="medio",
                    )
                    review_items_created += 1
                continue
            d = mapped["data"]
            running_sum += int(d["amount_cents"] or 0)
            desc_norm = (d["description"] or "").strip().lower()
            # linha de total declarada: não é lançamento; confere soma
            if desc_norm in {"total", "totais", "total geral", "total do periodo", "total do período"} or desc_norm.startswith("total:"):
                summary_rows += 1
                declared = int(d["amount_cents"])
                if abs(declared) != abs(running_sum - declared) and abs(declared - (running_sum - declared)) > 1:
                    self.reviews.create_if_new(
                        business_id, "total_incorreto",
                        f"Total declarado na linha {idx} não confere com a soma",
                        f"{path.name}, linha {idx}",
                        document_id=doc_id,
                        found=f"Total declarado: {declared/100:.2f}; soma das linhas anteriores: {(running_sum-declared)/100:.2f}.",
                        why="Um total divergente pode indicar linha faltando ou valor incorreto. Não tratamos como prejuízo.",
                        possible_causes="Linha excluída, valor digitado errado ou total de outro período.",
                        impact="Nenhum direto: a linha de total não é importada.",
                        what_to_check="Some as linhas no arquivo original e compare com o total.",
                        impact_level="medio",
                    )
                    review_items_created += 1
                running_sum -= declared
                continue

            if mapped["warnings"]:
                ambiguous_dates += 1

            entry = Entry(
                business_id=business_id, entry_date=d["entry_date"], description=d["description"],
                amount_cents=int(d["amount_cents"]), entry_type=d["entry_type"], category=d["category"],
                status=d["status"], due_date=d.get("due_date"), settled_date=d.get("settled_date"),
                origin="import", reference_id=d["reference_id"], document_id=doc_id, source_row=idx,
                source_field=mapping.get("amount"), original_value=d["original_value"],
                confidence="confirmado",
            )
            if period_start and entry.entry_date < period_start or period_end and entry.entry_date > period_end:
                self.reviews.create_if_new(
                    business_id, "periodo_incompativel",
                    f"Lançamento fora do período informado (linha {idx})", f"{path.name}, linha {idx}",
                    document_id=doc_id, entry_id=None,
                    found=f"Data {entry.entry_date} fora do período {period_start} a {period_end}.",
                    why="O lançamento foi importado, mas pode pertencer a outro mês.",
                    possible_causes="Período informado incorretamente ou arquivo com datas de outro mês.",
                    impact="O valor entra no mês da própria data, não necessariamente no período esperado.",
                    what_to_check="Confirme a data no arquivo original.",
                    impact_level="baixo",
                )
                review_items_created += 1

            # identificador repetido no mesmo arquivo -> ambíguo
            refkey = (entry.reference_id, entry.entry_type) if entry.reference_id else None
            key = (entry.entry_date, entry.amount_cents, entry.description.strip().lower(), entry.entry_type)
            if refkey and refkey in seen_ref:
                skipped_duplicates += 1
                self.reviews.create_if_new(
                    business_id, "correspondencia_ambigua",
                    f"Identificador repetido no arquivo: {entry.reference_id}", f"{path.name}, linha {idx}",
                    document_id=doc_id,
                    found=f"O identificador “{entry.reference_id}” aparece mais de uma vez no arquivo.",
                    why="Registros com o mesmo identificador podem ser duplicidade ou estorno. Não decidimos sozinhos.",
                    possible_causes="Estorno, correção ou erro de digitação.",
                    impact="A segunda ocorrência ficou fora dos totais até revisão.",
                    what_to_check="Confira as linhas com esse identificador no arquivo original.",
                    impact_level="medio",
                )
                review_items_created += 1
                continue
            if key in seen_key and not refkey:
                skipped_duplicates += 1
                self.reviews.create_if_new(
                    business_id, "registro_duplicado",
                    f"Linha repetida dentro do arquivo: {entry.description or entry.entry_date}", f"{path.name}, linha {idx}",
                    document_id=doc_id,
                    found=f"Linha {idx} é idêntica a uma linha anterior do mesmo arquivo (data, valor, descrição e tipo).",
                    why="Pode ser duplicidade. Não removemos automaticamente transações legítimas iguais.",
                    possible_causes="Cópia acidental da linha, ou duas vendas iguais no mesmo dia.",
                    impact="A repetição ficou fora dos totais até revisão.",
                    what_to_check="Confira no arquivo se as duas linhas existem de verdade.",
                    impact_level="baixo",
                )
                review_items_created += 1
                continue
            if self._find_existing_duplicate(business_id, entry):
                skipped_duplicates += 1
                self.reviews.create_if_new(
                    business_id, "registro_duplicado",
                    f"Registro já existente: {entry.description or entry.entry_date}", f"{path.name}, linha {idx}",
                    document_id=doc_id,
                    found=f"Já existe lançamento com mesma data, valor, tipo, descrição e categoria (ou mesmo identificador {entry.reference_id}).",
                    why="Importar de novo duplicaria valores.",
                    possible_causes="O registro já foi importado por outro arquivo ou lançado manualmente.",
                    impact="Nenhum: o registro repetido não foi inserido.",
                    what_to_check="Confira se o lançamento existente é realmente o mesmo.",
                    impact_level="baixo",
                )
                review_items_created += 1
                continue

            if refkey:
                seen_ref[refkey] = idx
            seen_key[key] = idx
            to_insert.append(entry)

        self._progress(progress_cb, f"Gravando {len(to_insert)} lançamento(s)…")
        for e in to_insert:
            self.entries.create(e)
            if e.category:
                self.misc.add_category(business_id, e.category, e.entry_type, commit=False)

        if ambiguous_dates:
            self.reviews.create_if_new(
                business_id, "data_invalida",
                f"Datas ambíguas interpretadas como dia/mês/ano em {path.name}", f"{path.name}",
                document_id=doc_id,
                found=f"{ambiguous_dates} linha(s) com dia e mês menores ou iguais a 12 (ex.: 03/04/2026).",
                why="Datas nesse formato podem estar em dia/mês ou mês/dia. O padrão brasileiro (dia/mês) foi aplicado.",
                possible_causes="Arquivo gerado por sistema com formato americano (mês/dia/ano).",
                impact="As datas podem estar trocadas se o arquivo usar mês/dia/ano.",
                what_to_check="Confira algumas datas no arquivo original. Se estiverem em mês/dia, reimporte escolhendo o formato.",
                impact_level="baixo",
            )
            review_items_created += 1

        summary = {
            "rows_total": total_rows, "inserted": len(to_insert), "skipped_duplicates": skipped_duplicates,
            "invalid_rows": invalid_rows, "summary_rows": summary_rows,
            "ambiguous_dates": ambiguous_dates, "review_items": review_items_created,
            "total_inserted_cents": sum(int(e.amount_cents) for e in to_insert),
            "sheet": table.sheet,
        }
        self.imports.create_import(business_id, doc_id, mapping_id, total_rows, len(to_insert),
                                   skipped_duplicates + invalid_rows, "concluida", summary)
        self.misc.audit(business_id, "import", doc_id, "importacao",
                        f"{path.name}: {len(to_insert)} inseridos, {skipped_duplicates} repetidos, {invalid_rows} inválidos")
        self._progress(progress_cb, "Importação concluída.")
        return {"status": "ok", "document_id": doc_id, "summary": summary, "message":
                f"{len(to_insert)} lançamento(s) importado(s) de {path.name}."
                + (f" {skipped_duplicates} repetido(s) ignorado(s)." if skipped_duplicates else "")
                + (f" {invalid_rows} linha(s) inválida(s) separada(s) para revisão." if invalid_rows else "")}

    # ------------------------------------------------------------------
    def save_photo(self, business_id: int, scan: PhotoScan, text: str, *, stage: bool = False) -> dict:
        """Confirma apenas a transcrição revisada. A imagem não é copiada para o banco."""
        text = text.strip()
        if not text or len(text) > MAX_TEXT:
            raise ImportErrorSafe("Confira o texto. Use de 1 a 50 mil caracteres.")
        try:
            check_file_size(scan.path)
            if file_sha256(scan.path) != scan.sha256:
                raise ImportErrorSafe("A foto mudou durante a conferência. Abra a imagem novamente.")
        except OSError as exc:
            raise ImportErrorSafe("A foto não está mais disponível. Selecione o arquivo novamente.") from exc
        values = amounts(text) if stage else []
        meta = {"text": text, "language": scan.language, "rotation": scan.rotation,
                "enhance": scan.enhance, "edited": text != scan.text, "staged": len(values)}
        with self.db.transaction(immediate=True):
            previous = self.docs.find_by_hash(business_id, scan.sha256)
            if previous:
                return {"status": "duplicado", "message": "Essa foto já está em Documentos. Use Ver texto."}
            doc_id = self.docs.create(business_id, scan.path.name, scan.sha256, scan.size_bytes,
                                      "foto", "evidencia", str(scan.path), status="texto_extraido", meta=meta)
            for value in values:
                self.staging.add(business_id, doc_id, None, None,
                                 {"kind": "valor", "text": value, "source": "foto"},
                                 reason="Valor lido da foto. Confira com o original.", state="pendente")
            self.misc.audit(business_id, "document", doc_id, "foto_registrada",
                            f"Transcrição salva. Valores para conferir: {len(values)}.")
        return {"status": "ok", "document_id": doc_id,
                "message": "Texto salvo neste computador." +
                (f" Valores para conferir: {len(values)}." if values else "")}

    def import_pdf(self, business_id: int, path: str | Path, progress_cb=None) -> dict:
        """Registra PDF textual em uma única transação: qualquer falha desfaz tudo."""
        with self.db.transaction(immediate=True):
            return self._import_pdf_locked(business_id, path, progress_cb)

    def _import_pdf_locked(self, business_id: int, path: str | Path, progress_cb=None) -> dict:
        path = Path(path)
        check_file_size(path)
        sha = file_sha256(path)
        existing = self.docs.find_by_hash(business_id, sha)
        if existing:
            prev = existing[-1]
            self.reviews.create_if_new(
                business_id, "arquivo_duplicado", f"Arquivo idêntico já importado: {path.name}",
                f"documento #{prev['id']}", document_id=prev["id"],
                found=f"O PDF “{path.name}” é idêntico ao documento #{prev['id']} já registrado.",
                why="Evitar documentos e evidências repetidas.",
                possible_causes="Cópia do mesmo arquivo.", impact="Nenhum.",
                what_to_check="Consulte o documento anterior.", impact_level="baixo",
            )
            return {"status": "duplicado", "duplicate_file": True, "previous_document_id": prev["id"],
                    "message": f"Este PDF já foi registrado em {prev['imported_at']} (documento #{prev['id']})."}

        self._progress(progress_cb, f"Lendo o PDF {path.name}…")
        pdf = read_pdf(path)
        meta = {"pages": len(pdf.pages), "has_text": pdf.has_text,
                "candidates": pdf.candidate_values[:50], "references": pdf.references}
        status = "texto_extraido" if pdf.has_text else "sem_texto"
        doc_id = self.docs.create(business_id, path.name, sha, path.stat().st_size, "pdf",
                                  "evidencia", str(path), status=status, meta=meta)
        created = 0
        if not pdf.has_text:
            self.reviews.create_if_new(
                business_id, "pdf_sem_texto", f"PDF sem texto extraível: {path.name}", f"{path.name}",
                document_id=doc_id,
                found=f"O arquivo “{path.name}” não tem camada de texto (parece digitalizado ou só imagem).",
                why="Nesta versão só é possível ler PDFs com texto. O conteúdo não pode ser analisado.",
                possible_causes="Documento escaneado, foto salva como PDF ou PDF protegido.",
                impact="O documento fica registrado como evidência, mas não contribui com informações.",
                what_to_check="Se tiver o arquivo original em planilha ou PDF com texto, importe-o.",
                impact_level="medio",
            )
            created += 1
        for cand in pdf.candidate_values[:30]:
            self.staging.add(business_id, doc_id, None, cand["page"],
                             {"kind": cand["kind"], "text": cand["text"], "page": cand["page"]},
                             reason="candidato_pdf", state="pendente")
        # referências a documentos ausentes
        doc_names = {d["filename"].lower() for d in self.docs.list(business_id)}
        folder = path.parent
        for ref in pdf.references:
            ref_name = Path(ref["reference"]).name
            if ref_name.lower() == path.name.lower():
                continue
            found_imported = ref_name.lower() in doc_names
            found_in_folder = (folder / ref_name).exists() if folder.exists() else False
            if not found_imported and not found_in_folder:
                self.reviews.create_if_new(
                    business_id, "documento_ausente",
                    f"Documento referenciado não localizado: {ref_name}", f"{path.name}, página {ref['page']}",
                    document_id=doc_id,
                    found=f"O documento “{path.name}” menciona “{ref_name}” na página {ref['page']}. O arquivo referenciado não localizado entre os documentos analisados.",
                    why="O arquivo citado pode conter detalhes que ajudariam a conferir os números.",
                    possible_causes="Arquivo ainda não emitido, salvo em outra pasta ou com outro nome.",
                    impact="A análise segue sem esse documento; a conferência pode ficar incompleta.",
                    what_to_check=f"Procure “{ref_name}” na pasta do negócio e importe-o se existir.",
                    impact_level="baixo",
                )
                created += 1
        self.misc.audit(business_id, "document", doc_id, "pdf_registrado",
                        f"{path.name}: {len(pdf.pages)} página(s), texto={'sim' if pdf.has_text else 'não'}")
        msg = (f"PDF registrado: {len(pdf.pages)} página(s), {len(pdf.candidate_values)} valor(es)/data(s) candidato(s) "
               f"separados para revisão (não entram automaticamente nos totais).")
        if not pdf.has_text:
            msg = "PDF registrado sem camada de texto. Para ler a página, use Digitalizar foto com uma imagem."
        self._progress(progress_cb, "PDF registrado.")
        return {"status": "ok", "document_id": doc_id, "summary": {
            "pages": len(pdf.pages), "has_text": pdf.has_text,
            "candidates": len(pdf.candidate_values), "references": len(pdf.references),
            "review_items": created}, "message": msg}

    # ------------------------------------------------------------------
    def stage_sample(self, business_id: int, path: str | Path, mapping: dict, options: dict,
                     vocabulary: list[str] | None = None) -> dict:
        """Analisa uma amostra com inconsistências SEM inserir lançamentos.

        As linhas válidas ficam em quarentena (source_records) e os problemas viram
        itens de revisão. Nada entra nos indicadores financeiros.
        """
        from app.engines.validation import suggest_category

        path = Path(path)
        kind = detect_kind(path)
        check_file_size(path)
        sha = file_sha256(path)
        table = read_csv(path) if kind == "csv" else read_xlsx(path)
        doc_id = self.docs.create(
            business_id, path.name, sha, path.stat().st_size, kind, "amostra", str(path),
            status="pendente_revisao", meta={"rows": table.row_count, "quarentena": True},
        )
        created = 0
        running = 0
        staged = 0
        seen_refs: set[str] = set()
        cats_seen: list[str] = []
        for idx, row in enumerate(table.rows, start=2):
            raw = {h: (row[i] if i < len(row) else "") for i, h in enumerate(table.headers)}
            mapped = map_row(raw, mapping, options)
            loc = f"{path.name}, linha {idx}"
            if not mapped["ok"]:
                errors = mapped["errors"]
                self.staging.add(business_id, doc_id, idx, None,
                                 {"raw": raw, "errors": errors}, reason="; ".join(errors))
                staged += 1
                cat = "data_invalida" if any("Data" in e for e in errors) else (
                    "valor_divergente" if any("Valor" in e for e in errors) else "campo_ausente")
                self.reviews.create_if_new(
                    business_id, cat, f"Amostra, linha {idx}: {errors[0]}", loc, document_id=doc_id,
                    found=f"Linha {idx} da amostra: {'; '.join(errors)}",
                    why="A linha não pode virar lançamento enquanto o dado estiver inválido.",
                    possible_causes="Campo vazio, data impossível ou valor em formato desconhecido.",
                    impact="Nada: a amostra está em quarentena e não entra nos indicadores.",
                    what_to_check="Corrija o dado no arquivo original e importe a versão corrigida.",
                    impact_level="medio",
                )
                created += 1
                continue
            d = mapped["data"]
            desc_norm = (d["description"] or "").strip().lower()
            if desc_norm == "total":
                declared = int(d["amount_cents"])
                if abs(declared - running) > 1:
                    self.reviews.create_if_new(
                        business_id, "total_incorreto",
                        f"Total declarado na linha {idx} não confere com a soma", loc, document_id=doc_id,
                        found=f"Total declarado: {declared/100:.2f}; soma das linhas anteriores: {running/100:.2f}.",
                        why="Um total divergente pode indicar linha faltando ou valor incorreto. Não tratamos como prejuízo.",
                        possible_causes="Linha excluída, valor digitado errado ou total de outro período.",
                        impact="Nada: a amostra está em quarentena.",
                        what_to_check="Some as linhas no arquivo original e compare com o total.",
                        impact_level="medio",
                    )
                    created += 1
                self.staging.add(business_id, doc_id, idx, None, {"raw": raw}, reason="linha de total")
                continue
            running += int(d["amount_cents"])
            if d["category"]:
                cats_seen.append(d["category"])
            ref = d["reference_id"]
            if ref and ref in seen_refs:
                self.staging.add(business_id, doc_id, idx, None, {"raw": raw, "data": d},
                                 reason="identificador repetido")
                staged += 1
                self.reviews.create_if_new(
                    business_id, "correspondencia_ambigua",
                    f"Identificador repetido na amostra: {ref}", loc, document_id=doc_id,
                    found=f"O identificador “{ref}” aparece mais de uma vez na amostra.",
                    why="Pode ser duplicidade ou estorno. O sistema não decide sozinho.",
                    possible_causes="Cópia da linha ou estorno da compra.",
                    impact="Nada: a amostra está em quarentena.",
                    what_to_check="Confira se as duas linhas representam a mesma compra.",
                    impact_level="medio",
                )
                created += 1
                continue
            if ref:
                seen_refs.add(ref)
            self.staging.add(business_id, doc_id, idx, None, {"raw": raw, "data": d},
                             reason="amostra para revisão")
            staged += 1
        vocab = vocabulary or []
        for cat in sorted(set(cats_seen)):
            others = sorted((set(cats_seen) | set(vocab)) - {cat})
            suggestion = suggest_category(cat, others, threshold=82)
            if suggestion:
                self.reviews.create_if_new(
                    business_id, "erro_textual",
                    f"Categoria “{cat}” parece ser “{suggestion}”", f"{path.name}: categoria {cat}",
                    document_id=doc_id,
                    found=f"A amostra usa “{cat}”, semelhante a “{suggestion}”.",
                    why="Grafias diferentes espalham os totais da mesma categoria.",
                    possible_causes="Erro de digitação.",
                    impact="Nada: a amostra está em quarentena.",
                    what_to_check=f"Corrija “{cat}” para “{suggestion}” se for o caso.",
                    impact_level="baixo",
                )
                created += 1
        self.misc.audit(business_id, "document", doc_id, "amostra_em_quarentena",
                        f"{path.name}: {staged} linha(s), {created} item(ns) de revisão")
        return {"status": "amostra", "document_id": doc_id, "staged": staged, "review_items": created}
