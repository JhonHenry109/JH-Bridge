"""Janela principal do JH Bridge: cabeçalho horizontal, navegação em texto e páginas."""
from __future__ import annotations

from datetime import date

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QButtonGroup, QFrame, QHBoxLayout, QLabel, QMainWindow, QPushButton, QSizePolicy,
    QStackedWidget, QVBoxLayout, QWidget,
)

from app import __version__
from app.core import paths
from app.core.money import month_range
from app.services.demo_service import find_demo_business, seed_demo
from app.ui import theme
from app.ui.dialogs import EntryDialog, HelpDialog, SettingsDialog
from app.ui.pages.business_page import BusinessPage
from app.ui.pages.documents_page import DocumentsPage
from app.ui.pages.goals_page import GoalsPage
from app.ui.pages.money_page import MoneyPage
from app.ui.pages.onboarding import OnboardingPage
from app.ui.pages.plan_page import PlanPage
from app.ui.pages.reviews_page import ReviewsPage
from app.ui.pages.scenarios_page import ScenariosPage
from app.ui.illustration import NavRail
from app.ui.widgets import BrandLockup, HeaderCombo, Toast, btn

MONTH_NAMES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho",
               "agosto", "setembro", "outubro", "novembro", "dezembro"]
PAGE_NAMES = ["Meu negócio", "Meu dinheiro", "Metas", "Cenários", "Meu plano", "Documentos", "Revisões"]


def month_label(y: int, m: int) -> str:
    return f"{MONTH_NAMES[m - 1].capitalize()} {y}"


class MainWindow(QMainWindow):
    def __init__(self, service):
        super().__init__()
        self.connect_service = None
        self.service = service
        self.business = None
        self.year, self.month = date.today().year, date.today().month
        self.scenario_prefill = None
        self._pages: dict[str, QWidget] = {}
        self._nav_buttons: dict[str, QPushButton] = {}
        self._current_name: str | None = None
        self._syncing = False

        self.setWindowTitle("JH Bridge")
        self.setMinimumSize(960, 580)
        self.resize(1366, 820)
        screen = self.screen()
        if screen is not None:
            avail = screen.availableGeometry()
            self.resize(min(1366, avail.width()-20), min(850, avail.height()-48))

        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        self._build_header()
        root.addWidget(self.header)
        root.addWidget(self.rail)

        self.stack = QStackedWidget()
        root.addWidget(self.stack, 1)
        self._build_footer()
        root.addWidget(self.footer)

        self.toast = Toast(central)

        # páginas
        self.onboarding = OnboardingPage(self)
        self.stack.addWidget(self.onboarding)
        for name, cls in [
            ("Meu negócio", BusinessPage), ("Meu dinheiro", MoneyPage), ("Metas", GoalsPage),
            ("Cenários", ScenariosPage), ("Meu plano", PlanPage), ("Documentos", DocumentsPage),
            ("Revisões", ReviewsPage),
        ]:
            page = cls(self)
            self._pages[name] = page
            self.stack.addWidget(page)

        # atalhos de teclado
        QShortcut(QKeySequence("Ctrl+N"), self, activated=lambda: self.open_new_entry())
        QShortcut(QKeySequence("F1"), self, activated=self.open_help)
        for i, name in enumerate(PAGE_NAMES, start=1):
            QShortcut(QKeySequence(f"Ctrl+{i}"), self, activated=lambda n=name: self.navigate(n))

        self._init_state()
        if self.business:
            try:
                from app.ui.connect_dialog import resume_connect
                resume_connect(self)
            except Exception:
                self.show_toast("Abra Conectar celular para conferir a rede salva.")

    # ------------------------------------------------------------------ cabeçalho / rodapé
    def _build_header(self):
        self.header = QFrame()
        self.header.setObjectName("Header")
        self.header.setFixedHeight(60)
        lay = QHBoxLayout(self.header)
        lay.setContentsMargins(24, 0, 18, 0)
        lay.setSpacing(12)

        brand_holder = QWidget()
        bh = QHBoxLayout(brand_holder)
        bh.setContentsMargins(0, 0, 0, 0)
        self.brand = BrandLockup()
        self.brand.setCursor(Qt.PointingHandCursor)
        self.brand.setToolTip("Ir para Meu negócio")
        self.brand.mousePressEvent = lambda e: self.navigate("Meu negócio")  # type: ignore[method-assign]
        bh.addWidget(self.brand)
        lay.addWidget(brand_holder)

        lay.addStretch(1)
        self.rail = QFrame()
        self.rail.setObjectName("Rail")
        self.rail.setFixedHeight(45)
        line = QHBoxLayout(self.rail)
        line.setContentsMargins(24, 0, 24, 1)
        self.nav_holder = NavRail()
        line.addWidget(self.nav_holder)
        nav = QHBoxLayout(self.nav_holder)
        nav.setContentsMargins(0, 0, 0, 0)
        nav.setSpacing(10)
        self.nav_group = QButtonGroup(self)
        self.nav_group.setExclusive(True)
        for name in PAGE_NAMES:
            b = QPushButton(name)
            b.setObjectName("NavBtn")
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            b.setFocusPolicy(Qt.StrongFocus)
            b.setToolTip(f"Ir para {name} (Ctrl+{PAGE_NAMES.index(name)+1})")
            b.clicked.connect(lambda _=False, n=name: self.navigate(n))
            self.nav_group.addButton(b)
            self._nav_buttons[name] = b
            b.setFixedHeight(40)
            nav.addWidget(b)
        self.nav_holder.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        nav.addStretch(1)

        # seletores à direita
        self.business_combo = HeaderCombo("Empresa", "Trocar ou cadastrar empresa")
        self.business_combo.currentIndexChanged.connect(self._business_combo_changed)
        lay.addWidget(self.business_combo)

        self.period_combo = HeaderCombo("Período de análise", "Alterar período de análise", calendar=True)
        self.period_combo.currentIndexChanged.connect(self._period_combo_changed)
        lay.addWidget(self.period_combo)

        help_b = QPushButton("Ajuda")
        help_b.setObjectName("HeaderLink")
        help_b.setCursor(Qt.PointingHandCursor)
        help_b.setToolTip("Conceitos explicados (F1)")
        help_b.clicked.connect(self.open_help)
        lay.addWidget(help_b)

        cfg_b = QPushButton("Configurações")
        cfg_b.setObjectName("HeaderLink")
        cfg_b.setCursor(Qt.PointingHandCursor)
        cfg_b.setToolTip("Animações, backup, dados locais e histórico")
        cfg_b.clicked.connect(self.open_settings)
        lay.addWidget(cfg_b)

    def _build_footer(self):
        self.footer = QFrame()
        self.footer.setObjectName("Footer")
        self.footer.setFixedHeight(28)
        lay = QHBoxLayout(self.footer)
        lay.setContentsMargins(28, 0, 24, 0)
        left = QLabel("Dados salvos neste computador")
        left.setToolTip(str(paths.data_dir()))
        left.setObjectName("Small")
        right = QLabel(f"JH Bridge   /   {__version__}")
        right.setObjectName("Small")
        lay.addWidget(left)
        lay.addStretch(1)
        self.connect_button = QPushButton("Conectar celular")
        self.connect_button.setFlat(True)
        self.connect_button.setCursor(Qt.PointingHandCursor)
        self.connect_button.setStyleSheet("QPushButton{color:#25483B;padding:1px 12px;font-weight:600;} QPushButton:hover{background:#DFE8DD;}")
        self.connect_button.clicked.connect(self.open_connect)
        lay.addWidget(self.connect_button)
        lay.addWidget(right)

    # ------------------------------------------------------------------ estado inicial
    def _init_state(self):
        businesses = self.service.list_businesses()
        if not businesses:
            self._rebuild_business_combo(None)
            self._show_onboarding()
            return
        # prefere a empresa demonstrativa se for a única, senão a primeira criada
        b = businesses[0]
        self._select_business(b, navigate_to="Meu negócio")

    def _show_onboarding(self):
        self.stop_connect()
        self.business = None
        self._current_name = None
        for b in self._nav_buttons.values():
            b.setChecked(False)
            b.setEnabled(False)
        self.nav_holder.setEnabled(False)
        self.rail.hide()
        self.nav_holder.select(None)
        self.period_combo.setEnabled(False)
        self.period_combo.clear()
        self.stack.setCurrentWidget(self.onboarding)
        self.onboarding.refresh()

    def _rebuild_business_combo(self, select_id: int | None):
        self._syncing = True
        self.business_combo.clear()
        businesses = self.service.list_businesses()
        for b in businesses:
            self.business_combo.addItem(b.name, b.id)
            if b.is_demo:
                self.business_combo.setItemData(
                    self.business_combo.count() - 1,
                    "Empresa demonstrativa fictícia — nenhum dado real", Qt.ToolTipRole)
        if businesses:
            self.business_combo.insertSeparator(self.business_combo.count())
        self.business_combo.addItem("＋ Novo negócio…", -1)
        if find_demo_business(self.service) is None:
            self.business_combo.addItem("Carregar empresa demonstrativa (fictícia)", -2)
        idx = self.business_combo.findData(select_id)
        if idx >= 0:
            self.business_combo.setCurrentIndex(idx)
        self._syncing = False

    def _select_business(self, b, navigate_to: str = "Meu negócio"):
        if self.connect_service and self.connect_service.bid != b.id:
            try:
                self.connect_service.switch_business(b.id)
            except Exception:
                self.stop_connect()
                self.show_toast("Confira as permissões do Connect antes de continuar.")
        self.business = b
        ly, lm = self.service.latest_data_month(b.id)
        self.year, self.month = ly, lm
        self._rebuild_business_combo(b.id)
        self._rebuild_period_combo()
        for btn_ in self._nav_buttons.values():
            btn_.setEnabled(True)
        self.nav_holder.setEnabled(True)
        self.rail.show()
        self.period_combo.setEnabled(True)
        self._refresh_nav_badges()
        self.navigate(navigate_to)

    def _rebuild_period_combo(self):
        if self.business is None:
            return
        self._syncing = True
        self.period_combo.clear()
        months = self.service.available_months(self.business.id)
        if (self.year, self.month) not in months:
            months.insert(0, (self.year, self.month))
        for y, m in months:
            self.period_combo.addItem(month_label(y, m), (y, m))
        # O Qt não compara tuplas Python por valor em findData.
        self.period_combo.setCurrentIndex(months.index((self.year, self.month)))
        self._syncing = False

    def period_label(self) -> str:
        return month_label(self.year, self.month)

    # ------------------------------------------------------------------ eventos de cabeçalho
    def _business_combo_changed(self, idx: int):
        if self._syncing:
            return
        data = self.business_combo.itemData(idx)
        if data == -1:
            self._show_onboarding()
            return
        if data == -2:
            self.load_demo_business()
            return
        if data is None:
            return
        current_id = self.business.id if self.business else None
        if data == current_id:
            return
        b = self.service.businesses.get(int(data))
        if b:
            self._select_business(b, navigate_to=self._current_name or "Meu negócio")

    def _period_combo_changed(self, idx: int):
        if self._syncing:
            return
        data = self.period_combo.itemData(idx)
        if not data:
            return
        self.year, self.month = int(data[0]), int(data[1])
        if self._current_name:
            page = self._pages.get(self._current_name)
            if page is not None:
                self._safe_refresh(page)

    # ------------------------------------------------------------------ navegação
    def navigate(self, name: str, subtab: int | None = None):
        if self.business is None:
            self._show_onboarding()
            return
        page = self._pages.get(name)
        if page is None:
            return
        self._current_name = name
        btn_ = self._nav_buttons.get(name)
        if btn_ is not None:
            btn_.setChecked(True)
            self.nav_holder.select(btn_)
        self.stack.setCurrentWidget(page)
        self._safe_refresh(page)
        if subtab is not None and hasattr(page, "select_subtab"):
            page.select_subtab(subtab)
        theme.fade_in(page.viewport(), 180)

    def _safe_refresh(self, page: QWidget):
        try:
            page.refresh()  # type: ignore[attr-defined]
        except Exception as exc:
            import logging
            logging.getLogger("jhbridge").exception("Erro ao atualizar página: %s", exc)
            self.show_toast(f"Não foi possível atualizar a página: {exc}")

    def _refresh_nav_badges(self):
        if self.business is None:
            return
        open_reviews = sum(
            1 for r in self.service.reviews.list(self.business.id)
            if r["status"] in {"aberto", "adiado", "info_solicitada"}
        )
        base = self._nav_buttons["Revisões"].text().split(" (")[0]
        self._nav_buttons["Revisões"].setText(f"{base} ({open_reviews})" if open_reviews else base)

    # ------------------------------------------------------------------ ações globais
    def show_toast(self, text: str, msec: int = 3800):
        self.toast.show_message(text, msec)
        self._place_toast()

    def _place_toast(self):
        self.toast.adjustSize()
        x = max(20, self.width() - self.toast.width() - 28)
        y = max(20, self.height() - self.toast.height() - 44)
        self.toast.move(x, y)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "rail"):
            margin = max(24, (self.width() - 1220) // 2)
            self.header.layout().setContentsMargins(margin, 0, margin, 0)
            self.rail.layout().setContentsMargins(margin-9, 0, margin-9, 1)
            self.footer.layout().setContentsMargins(margin, 0, margin, 0)
        if hasattr(self, "toast"):
            self._place_toast()

    def on_data_changed(self):
        """Chamado depois de salvar, importar, excluir ou restaurar."""
        if self.business is None:
            return
        self._rebuild_period_combo()
        self._refresh_nav_badges()
        if self._current_name:
            page = self._pages.get(self._current_name)
            if page is not None:
                self._safe_refresh(page)

    def invalidate_pages(self):
        self._refresh_nav_badges()

    def on_business_created(self, b, mode: str):
        self._rebuild_business_combo(b.id)
        target = {"documentos": "Documentos", "zero": "Meu dinheiro"}.get(mode, "Meu negócio")
        self._select_business(b, navigate_to=target)
        self.show_toast(f"Negócio “{b.name}” criado. Você pode importar e registrar quando quiser.")

    def load_demo_business(self):
        try:
            res = seed_demo(self.service)
        except Exception as exc:
            self.show_toast(f"Não foi possível carregar a demonstração: {exc}")
            self._rebuild_business_combo(self.business.id if self.business else None)
            return
        b = self.service.businesses.get(res["business_id"])
        if b:
            self._select_business(b, navigate_to="Meu negócio")
            self.show_toast("Empresa demonstrativa fictícia carregada: Mercado Oliveira. Nenhum dado real foi usado.")

    def reload_after_restore(self):
        businesses = self.service.list_businesses()
        if not businesses:
            self._rebuild_business_combo(None)
            self._show_onboarding()
            return
        keep = None
        if self.business:
            for b in businesses:
                if b.id == self.business.id:
                    keep = b
                    break
        b = keep or businesses[0]
        # recria as páginas para descartar referências antigas
        self.scenario_prefill = None
        self._select_business(b, navigate_to=self._current_name or "Meu negócio")

    def open_new_entry(self, preset_type: str | None = None):
        if self.business is None:
            return
        dlg = EntryDialog(self.service, self.business.id, preset_type=preset_type, parent=self)
        if dlg.exec():
            self.show_toast("Lançamento salvo. Os indicadores foram atualizados.")
            self.on_data_changed()

    def open_help(self):
        HelpDialog(self).exec()

    def open_connect(self):
        if self.business is None:
            self.show_toast("Selecione uma empresa para conectar.")
            return
        try:
            from app.ui.connect_dialog import ConnectDialog
            dlg = ConnectDialog(self)
            dlg.quick_connect()
            dlg.exec()
            dlg.deleteLater()
        except Exception:
            self.show_toast("Não foi possível abrir os dispositivos. Verifique o perfil do Windows.")

    def stop_connect(self):
        if self.connect_service:
            self.connect_service.stop()
            self.connect_service = None
            self.connect_button.setText("Conectar celular")

    def closeEvent(self, event):
        self.stop_connect()
        super().closeEvent(event)

    def open_settings(self):
        if self.connect_service and self.connect_service.running:
            self.show_toast("Desative o Connect antes de acessar as opções de restauração.")
            return
        self.stop_connect()
        dlg = SettingsDialog(self.service, self, self)
        dlg.exec()
        if self._current_name:
            page = self._pages.get(self._current_name)
            if page is not None:
                self._safe_refresh(page)
