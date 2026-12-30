"""Primeiro acesso: 'Vamos conhecer seu negócio.'"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QComboBox, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QVBoxLayout, QWidget

from app.ui import theme
from app.ui.illustration import BridgeLandscape
from app.ui.widgets import InfoNote, PageHeader, ScrollPage, btn, hline, label


class OnboardingPage(ScrollPage):
    def __init__(self, window, parent=None):
        super().__init__(parent)
        self.window = window
        self._build()

    def _build(self):
        self.clear()
        split = QHBoxLayout()
        split.setSpacing(24)
        welcome = QFrame()
        welcome.setObjectName("Hero")
        side = QVBoxLayout(welcome)
        side.setSpacing(0)
        side.setContentsMargins(0, 0, 0, 0)
        head = QVBoxLayout()
        head.setContentsMargins(26, 30, 25, 0)
        head.setSpacing(14)
        head.addWidget(label("JH BRIDGE   /   BOAS-VINDAS", "HeroCaption"))
        head.addWidget(label("Vamos conhecer seu negócio.", "HeroTitle"))
        head.addWidget(label("Acompanhe suas vendas, organize recibos e planeje o próximo mês.", "HeroLead"))
        side.addLayout(head)
        side.addStretch()
        scene = BridgeLandscape()
        scene.setFixedHeight(182)
        side.addWidget(scene)
        foot = QVBoxLayout()
        foot.setContentsMargins(25, 22, 25, 26)
        foot.setSpacing(12)
        foot.addWidget(label("Prefere explorar primeiro? Use os dados fictícios do Mercado Oliveira.", "HeroLead"))
        demo = btn("Abrir demonstração", "Gold")
        demo.clicked.connect(self._load_demo)
        foot.addWidget(demo)
        side.addLayout(foot)
        split.addWidget(welcome, 4)
        body = QFrame()
        body.setObjectName("Metrics")
        v = QVBoxLayout(body)
        v.setSpacing(14)
        v.setContentsMargins(28, 24, 28, 24)
        split.addWidget(body, 7)
        self.v.addLayout(split)
        v.addWidget(PageHeader("Primeiro acesso", "Cadastre seu negócio",
                               "Só o nome é obrigatório. Você pode completar o restante depois."))
        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText("Ex.: Mercado Oliveira")
        self.name_edit.setMaxLength(120)
        self.what_edit = QLineEdit()
        self.what_edit.setPlaceholderText("Ex.: mercado de bairro, barbearia, prestação de serviços")
        self.time_combo = QComboBox()
        self.time_combo.setEditable(True)
        self.time_combo.addItems(["", "Menos de 6 meses", "6 a 12 meses", "1 a 2 anos", "3 a 5 anos", "Mais de 5 anos"])
        self.team_combo = QComboBox()
        self.team_combo.setEditable(True)
        self.team_combo.addItems(["", "Só eu", "Eu e mais 1 pessoa", "Equipe de 2 a 5 pessoas", "Mais de 5 pessoas"])
        self.records_combo = QComboBox()
        self.records_combo.setEditable(True)
        self.records_combo.addItems(["", "Não registro", "Caderno", "Planilhas", "Sistema ou aplicativo",
                                     "Máquina de cartão", "Caderno e planilhas"])
        self.concern_combo = QComboBox()
        self.concern_combo.setEditable(True)
        self.concern_combo.addItems(["", "Caixa apertado no fim do mês", "Gastos altos", "Vendas baixas",
                                     "Não sei quanto realmente sobra", "Organizar as finanças", "Outra"])
        self.goal_edit = QLineEdit()
        self.goal_edit.setPlaceholderText("Ex.: aumentar o faturamento sem perder o controle dos gastos")

        form = QGridLayout()
        form.setHorizontalSpacing(18)
        form.setVerticalSpacing(7)
        for col in range(2):
            form.setColumnStretch(col, 1)
        for row, col, span, text, widget in [
            (0, 0, 2, "Nome do negócio *", self.name_edit),
            (1, 0, 2, "Produtos ou serviços", self.what_edit),
            (2, 0, 1, "Tempo de atividade", self.time_combo),
            (2, 1, 1, "Tamanho da equipe", self.team_combo),
            (3, 0, 1, "Como registra as vendas?", self.records_combo),
            (3, 1, 1, "Principal preocupação", self.concern_combo),
            (4, 0, 2, "Seu próximo objetivo", self.goal_edit),
        ]:
            lb = label(text, "FormLabel")
            lb.setBuddy(widget)
            widget.setAccessibleName(text)
            if isinstance(widget, QComboBox):
                widget.setMinimumContentsLength(12)
                widget.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
                widget.lineEdit().setPlaceholderText("Selecione ou digite")
            form.addWidget(lb, 2*row, col, 1, span)
            form.addWidget(widget, 2*row+1, col, 1, span)
        v.addLayout(form)

        v.addWidget(label("COMO VOCÊ QUER COMEÇAR?", "SubTitle", wrap=False))
        self.mode_combo = QComboBox()
        self.mode_combo.addItem("Importar fotos, planilhas ou PDFs", "documentos")
        self.mode_combo.addItem("Registrar meus lançamentos", "zero")
        self.mode_combo.addItem("Combinar lançamentos e documentos", "poucos")
        self.mode_combo.setCurrentIndex(2)
        v.addWidget(self.mode_combo)
        self.error_label = QLabel("")
        self.error_label.setStyleSheet(f"color:{theme.RED}; font-size:12px;")
        self.error_label.setWordWrap(True)
        self.error_label.hide()
        v.addWidget(self.error_label)

        row = QHBoxLayout()
        row.setSpacing(10)
        create = btn("Criar meu negócio", "Primary")
        create.clicked.connect(self._create)
        row.addWidget(create)
        row.addWidget(label("Seus dados ficam neste computador.", "Small"))
        row.addStretch(1)
        v.addLayout(row)
        self.name_edit.setFocus()

    def refresh(self):
        pass

    def _collect(self) -> dict:
        return {
            "name": self.name_edit.text().strip(),
            "business_what": self.what_edit.text().strip(),
            "time_in_business": self.time_combo.currentText().strip(),
            "team": self.team_combo.currentText().strip(),
            "how_records": self.records_combo.currentText().strip(),
            "main_concern": self.concern_combo.currentText().strip(),
            "main_goal": self.goal_edit.text().strip(),
            "onboarding_mode": self.mode_combo.currentData(),
        }

    def _create(self):
        self.error_label.show()
        data = self._collect()
        if not data["name"]:
            self.error_label.setText("Informe ao menos o nome do negócio para começar.")
            self.name_edit.setFocus()
            return
        try:
            b = self.window.service.create_business(data)
        except Exception as exc:
            self.error_label.setText(str(exc))
            return
        self.error_label.hide()
        self.window.on_business_created(b, data["onboarding_mode"])

    def _load_demo(self):
        self.window.load_demo_business()
