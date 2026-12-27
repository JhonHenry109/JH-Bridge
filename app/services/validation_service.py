"""Validação global: duplicidades, sugestões de padronização de categorias e textos."""
from __future__ import annotations

import re

from app.core.db import Database
from app.engines.validation import find_duplicate_groups, suggest_category
from app.repositories.repo import EntryRepo, MiscRepo, ReviewRepo


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s or "").strip()


class ValidationService:
    def __init__(self, db: Database):
        self.db = db
        self.entries = EntryRepo(db)
        self.reviews = ReviewRepo(db)
        self.misc = MiscRepo(db)

    def scan(self, business_id: int) -> dict:
        """Procura problemas nos lançamentos. Apenas sugere; não altera nem exclui nada."""
        entries = self.entries.list(business_id)
        created = 0

        # 1) grupos de lançamentos iguais
        groups = find_duplicate_groups(entries)
        # grupos em que cada lançamento tem identificador próprio e distinto são transações
        # legítimas iguais (ex.: duas vendas de R$ 100 no mesmo dia), não duplicidades.
        def _distinct_refs(g):
            refs = [e.reference_id for e in g]
            return all(refs) and len(set(refs)) == len(refs)
        valid_groups = [g for g in groups if not _distinct_refs(g)]
        for g in valid_groups[:20]:
            first = g[0]
            key = f"{first.entry_date}|{first.amount_cents}|{first.entry_type}|{first.description}"
            rid = self.reviews.create_if_new(
                business_id, "registro_duplicado",
                f"Lançamentos iguais: {first.description or first.entry_date} ({len(g)}x)", key,
                entry_id=first.id,
                found=(f"{len(g)} lançamentos com mesma data ({first.entry_date}), valor, tipo e descrição: "
                       f"“{first.description or 'sem descrição'}”."),
                why="Podem ser duplicidades ou vendas legitimamente iguais no mesmo dia. O sistema não remove sozinho.",
                possible_causes="Lançamento repetido manualmente; arquivos diferentes com a mesma venda.",
                impact=f"Se forem duplicidades, o total dessa data está {len(g)-1}x repetido.",
                what_to_check="Confira os comprovantes ou o arquivo original e exclua apenas os repetidos confirmados.",
                impact_level="medio",
            )
            if rid:
                created += 1

        # 2) categorias com grafia parecida
        cats = sorted({_norm(e.category) for e in entries if _norm(e.category)})
        vocab_fixed = ["Aluguel", "Energia elétrica", "Internet", "Ajudante", "Mercadorias", "Vendas", "Impostos"]
        vocabulary = sorted(set(cats) | set(vocab_fixed))
        for cat in cats:
            if cat in vocab_fixed:
                continue
            suggestion = suggest_category(cat, vocabulary, threshold=84)
            if suggestion and suggestion != cat:
                rid = self.reviews.create_if_new(
                    business_id, "erro_textual",
                    f"Categoria “{cat}” parece ser “{suggestion}”", f"categoria: {cat}",
                    found=f"A categoria “{cat}” é semelhante a “{suggestion}”, que já é usada.",
                    why="Categorias escritas de formas diferentes espalham os totais e dificultam a comparação.",
                    possible_causes="Erro de digitação ou falta de acento.",
                    impact="O total por categoria pode ficar dividido entre duas grafias.",
                    what_to_check=f"Confira se “{cat}” deveria ser “{suggestion}” e corrija os lançamentos que quiser.",
                    impact_level="baixo",
                )
                if rid:
                    created += 1

        # 3) espaços extras ou descrições muito curtas
        weird = [e for e in entries if e.description and (_norm(e.description) != e.description or len(e.description.strip()) < 2)]
        if weird:
            rid = self.reviews.create_if_new(
                business_id, "erro_textual",
                f"{len(weird)} descrição(ões) com espaços extras ou muito curtas", "descricoes",
                found=f"Exemplo: “{weird[0].description!r}” (lançamento #{weird[0].id}).",
                why="Descrições inconsistentes dificultam buscar e comparar lançamentos.",
                possible_causes="Digitação rápida ou colagem de planilha.",
                impact="Nenhum impacto financeiro direto.",
                what_to_check="Revise as descrições apontadas e edite se desejar.",
                impact_level="baixo",
            )
            if rid:
                created += 1

        # 4) campos ausentes importantes
        no_cat = [e for e in entries if not _norm(e.category) and e.entry_type in
                  {"custo_variavel", "despesa_fixa", "outra_despesa", "imposto"}]
        if no_cat:
            rid = self.reviews.create_if_new(
                business_id, "campo_ausente",
                f"{len(no_cat)} despesa(s) sem categoria", "categoria_ausente",
                found=f"Exemplo: lançamento #{no_cat[0].id} — “{no_cat[0].description}” ({no_cat[0].entry_date}).",
                why="Sem categoria não é possível comparar para onde o dinheiro está indo.",
                possible_causes="Importação sem coluna de categoria; lançamento rápido.",
                impact="A distribuição de gastos por categoria fica incompleta.",
                what_to_check="Edite os lançamentos e informe uma categoria simples (ex.: Mercadorias, Aluguel).",
                impact_level="baixo",
            )
            if rid:
                created += 1

        self.misc.audit(business_id, "validation", None, "varredura", f"{created} novo(s) item(ns) de revisão")
        return {"created": created, "duplicate_groups": len(groups), "total_open": self.reviews.count_open(business_id)}
