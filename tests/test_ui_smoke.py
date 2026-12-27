"""Teste de fumaça da interface real (Qt em modo offscreen): navegação, páginas e diálogos."""
from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app.core.db import Database  # noqa: E402
from app.services.app_service import AppService  # noqa: E402
from app.services.demo_service import seed_demo  # noqa: E402


@pytest.fixture(scope="module", autouse=True)
def _motion_off(qapp):
    from app.ui import theme
    theme.Motion.init(False)


def test_fluxo_completo_da_interface(qapp, tmp_path, monkeypatch):
    monkeypatch.setenv("JHBRIDGE_DATA_DIR", str(tmp_path / "data"))
    from app.ui.main_window import MainWindow
    db = Database(tmp_path / "app.db")
    svc = AppService(db)
    win = MainWindow(svc)
    win.show()
    qapp.processEvents()

    # primeiro acesso
    assert win.stack.currentWidget() is win.onboarding
    assert win.onboarding.name_edit is not None

    # cadastro de empresa pelo formulário de primeiro acesso
    win.onboarding.name_edit.setText("Barbearia Teste")
    win.onboarding.what_edit.setText("Cortes e barba")
    win.onboarding.mode_combo.setCurrentIndex(1)  # começar do zero
    win.onboarding._create()
    qapp.processEvents()
    assert win.business is not None and win.business.name == "Barbearia Teste"
    assert win._current_name == "Meu dinheiro"

    # adicionar lançamento manual
    r = svc.add_entry(win.business.id, {"entry_date": "10/11/2026", "amount_cents": 10000,
                                        "entry_type": "venda", "description": "Corte", "category": "Serviços"})
    assert r["ok"]
    win.year, win.month = 2026, 11
    win.on_data_changed()
    qapp.processEvents()

    # navegar por todas as páginas sem erro
    for name in ["Meu negócio", "Meu dinheiro", "Metas", "Cenários", "Meu plano", "Documentos", "Revisões"]:
        win.navigate(name)
        qapp.processEvents()
        assert win.stack.currentWidget() is win._pages[name]

    money = win._pages["Meu dinheiro"]
    win.navigate("Meu dinheiro")
    qapp.processEvents()
    assert money.model.rowCount() == 1

    # cenários: todos os subtabs
    scen = win._pages["Cenários"]
    win.navigate("Cenários")
    qapp.processEvents()
    for i in range(6):
        scen.select_subtab(i)
        qapp.processEvents()
    scen.select_subtab(0)
    scen._run_growth()
    scen._run_campaign()
    scen._run_price()
    scen._run_automation()
    scen._run_projection()
    qapp.processEvents()

    # diálogo de ajuda e conceitos
    from app.ui.dialogs import HelpDialog
    help_dlg = HelpDialog(win)
    assert help_dlg.list.count() == 14
    help_dlg.var_slider.setValue(50)
    help_dlg.fix_slider.setValue(30)
    help_dlg.close()

    # diálogo de lançamento: salvar pelo formulário
    from app.ui.dialogs import EntryDialog
    dlg = EntryDialog(svc, win.business.id, parent=win)
    dlg.type_combo.setCurrentIndex(dlg.type_combo.findData("despesa_fixa"))
    dlg.date_edit.setText("15/11/2026")
    dlg.amount_edit.setText("50,00")
    dlg.desc_edit.setText("Internet")
    dlg.cat_combo.setCurrentText("Internet")
    dlg.accept()
    qapp.processEvents()
    assert len(svc.list_entries(win.business.id)) == 2

    # validação de erro no diálogo (data inválida)
    dlg2 = EntryDialog(svc, win.business.id, parent=win)
    dlg2.date_edit.setText("99/99/2026")
    dlg2.amount_edit.setText("abc")
    dlg2.accept()
    assert "válida" in dlg2.error_label.text()
    dlg2.close()

    # adicionar ao plano e restrição
    res = svc.add_action(win.business.id, {"strategy_id": "registrar_gastos_diariamente",
                                           "title": "Registrar gastos diariamente"})
    assert res["ok"]
    win.navigate("Meu plano")
    qapp.processEvents()
    assert win._pages["Meu plano"].catalog_layout.count() > 0

    win.navigate("Revisões")
    qapp.processEvents()
    win.navigate("Documentos")
    qapp.processEvents()

    # empresa demonstrativa pela interface
    win.load_demo_business()
    qapp.processEvents()
    assert win.business.name == "Mercado Oliveira"
    assert win.business.is_demo is True
    win.navigate("Meu negócio")
    qapp.processEvents()
    scen = win._pages["Cenários"]
    win.navigate("Cenários")
    qapp.processEvents()
    assert scen.last_scenario_result is not None
    assert scen.last_scenario_result["scenarios"]["base"]["result_cents"] == 55000
    win.close()
    db.close()


def test_redimensionamento_e_estado_vazio(qapp, tmp_path, monkeypatch):
    monkeypatch.setenv("JHBRIDGE_DATA_DIR", str(tmp_path / "data"))
    from app.ui.main_window import MainWindow
    db = Database(tmp_path / "vazio.db")
    svc = AppService(db)
    b = svc.create_business({"name": "Empresa Vazia"})
    win = MainWindow(svc)
    win.resize(1100, 700)
    win.show()
    qapp.processEvents()
    for name in ["Meu negócio", "Meu dinheiro", "Metas", "Cenários", "Meu plano", "Documentos", "Revisões"]:
        win.navigate(name)
        qapp.processEvents()
    a = svc.analyze(b.id, win.year, win.month)
    assert a["metrics"]["has_data"] is False
    win.resize(1920, 1080)
    qapp.processEvents()
    win.close()
    db.close()


def test_periodos_e_indicadores_no_cabecalho(qapp, demo_service, monkeypatch):
    from datetime import date

    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QLabel

    from app.ui.main_window import MainWindow

    class Dezembro(date):
        @classmethod
        def today(cls):
            return cls(2026, 12, 15)

    # Dezembro (mês corrente) sem dados, novembro com os últimos lançamentos.
    monkeypatch.setattr("app.services.app_service.date", Dezembro)
    svc, _ = demo_service
    win = MainWindow(svc)
    try:
        win.resize(1080, 760)
        win.show()
        qapp.processEvents()
        period = win.period_combo
        assert period.currentData() == (win.year, win.month) == (2026, 11)
        for combo, tip in [(period, "Alterar período de análise"),
                           (win.business_combo, "Trocar ou cadastrar empresa")]:
            assert combo.toolTip() == tip
            assert combo.cursor().shape() == Qt.PointingHandCursor
            assert combo.focusPolicy() & Qt.TabFocus
            QTest.mouseClick(combo, Qt.LeftButton, pos=combo.rect().center())
            qapp.processEvents()
            assert combo.view().isVisible()
            combo.hidePopup()

        for key, month, values in [
            (Qt.Key_Down, 10, ["R$ 3.600,00", "R$ 3.300,00", "R$ 300,00"]),
            (Qt.Key_Up, 11, ["R$ 4.000,00", "R$ 3.600,00", "R$ 400,00"]),
            (Qt.Key_Up, 12, ["—", "—", "—"]),
        ]:
            QTest.keyClick(period, key)
            qapp.processEvents()
            assert period.currentData() == (win.year, win.month) == (2026, month)
            labels = win.stack.currentWidget().findChildren(QLabel, "SerifNumber")
            assert [label.text() for label in labels if label.isVisible()][:3] == values
    finally:
        win.close()


def test_troca_cadastro_isolamento_e_animacoes(qapp, demo_service):
    from PySide6.QtWidgets import QPushButton

    from app.ui import theme
    from app.ui.dialogs import SettingsDialog
    from app.ui.main_window import MainWindow

    svc, _ = demo_service
    win = MainWindow(svc)
    original_motion = theme.Motion.enabled
    try:
        win.show()
        qapp.processEvents()
        company = win.business_combo
        demo_id = win.business.id
        demo_entries = svc.list_entries(demo_id)
        assert demo_entries
        company.setCurrentIndex(company.findData(-1))
        assert win.stack.currentWidget() is win.onboarding
        assert company.currentData() == -1
        assert not win.period_combo.isEnabled() and not win.period_combo.currentText()
        # Voltar ao negócio original sem ter de concluir o cadastro.
        company.setCurrentIndex(company.findData(demo_id))
        assert win.business.id == demo_id
        company.setCurrentIndex(company.findData(-1))
        form = win.onboarding
        form.name_edit.setText("Barbearia Teste")
        form.what_edit.setText("Cortes e barba")
        form.mode_combo.setCurrentIndex(1)
        next(b for b in form.findChildren(QPushButton) if b.text() == "Criar meu negócio").click()
        qapp.processEvents()
        other_id = win.business.id
        assert other_id != demo_id and company.currentText() == "Barbearia Teste"
        assert not svc.list_entries(other_id)
        assert svc.add_entry(other_id, {"entry_date": "10/11/2026", "amount_cents": 10000,
                                        "entry_type": "venda", "description": "Corte",
                                        "category": "Serviços"})["ok"]
        for business_id, count in [(demo_id, len(demo_entries)), (other_id, 1)]:
            company.setCurrentIndex(company.findData(business_id))
            qapp.processEvents()
            assert win.business.id == business_id
            assert len(svc.list_entries(win.business.id)) == count
            assert win.period_combo.currentData() == (2026, 11)
            expected = svc.list_entries(business_id, start="2026-11-01", end="2026-11-30")
            shown = win._pages["Meu dinheiro"].model.entries
            assert shown and all(e.business_id == business_id for e in shown)
            assert sorted(e.id for e in shown) == sorted(e.id for e in expected)
        settings = SettingsDialog(svc, win, win)
        for reduced in (original_motion, not original_motion):
            settings.motion_check.click()
            assert settings.motion_check.isChecked() == reduced
            assert theme.Motion.enabled != reduced
            assert svc.get_setting("reduce_motion") == str(int(reduced))
        settings.close()
    finally:
        theme.Motion.enabled = original_motion
        win.close()
