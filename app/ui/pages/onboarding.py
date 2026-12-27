"""Primeiro acesso: 'Vamos conhecer seu negócio.'"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QComboBox, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QVBoxLayout, QWidget

from app.ui import theme
from app.ui.widgets import InfoNote, PageHeader, ScrollPage, btn, hline, label


class OnboardingPage(ScrollPage):
    def __init__(self, window, parent=None):
        super().__init__(parent)
        self.window = window
        self._build()

    def _build(self):
        self.clear()
        v = self.v
        v.addWidget(PageHeader(
            "Primeiro acesso",
            "Vamos conhecer seu negócio.",
            "Responda só o que quiser. Você pode deixar campos em branco e completar depois.",
        ))
        v.addWidget(hline())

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

        form = QFormLayout()
        form.setSpacing(10)
        form.setLabelAlignment(Qt.AlignLeft | Qt.AlignTop)
        for text, widget in [
            ("Qual é o nome do seu negócio? *", self.name_edit),
            ("O que você vende ou qual serviço oferece?", self.what_edit),
            ("Há quanto tempo está funcionando?", self.time_combo),
            ("Trabalha sozinho ou possui equipe?", self.team_combo),
            ("Como registra suas vendas atualmente?", self.records_combo),
            ("Qual é sua principal preocupação?", self.concern_combo),
            ("Qual objetivo deseja alcançar?", self.goal_edit),
        ]:
            lb = label(text, "SubTitle")
            lb.setMinimumWidth(215)
            form.addRow(lb, widget)
        v.addLayout(form)

        v.addWidget(label("COMO VOCÊ QUER COMEÇAR?", "SubTitle", wrap=False))
        self.mode_combo = QComboBox()
        self.mode_combo.addItem("A. Já possuo documentos — quero importar planilhas, relatórios e arquivos", "documentos")
        self.mode_combo.addItem("B. Quero começar do zero — vou registrar tudo no aplicativo", "zero")
        self.mode_combo.addItem("C. Tenho poucas informações — vou combinar registros manuais e importação", "poucos")
        self.mode_combo.setCurrentIndex(2)
        v.addWidget(self.mode_combo)
        v.addWidget(label(
            "As opções mudam apenas o próximo passo sugerido. Você poderá importar e registrar quando quiser. "
            "Não pedimos CNPJ, CPF ou dados pessoais.", "Small"))

        self.error_label = QLabel("")
        self.error_label.setStyleSheet(f"color:{theme.RED}; font-size:12px;")
        self.error_label.setWordWrap(True)
        v.addWidget(self.error_label)

        row = QHBoxLayout()
        row.setSpacing(10)
        create = btn("Criar meu negócio", "Primary")
        create.clicked.connect(self._create)
        demo = btn("Conhecer com dados de demonstração", "Ghost",
                   "Carrega a empresa fictícia Mercado Oliveira para você explorar o programa")
        demo.clicked.connect(self._load_demo)
        row.addWidget(create)
        row.addWidget(demo)
        row.addStretch(1)
        v.addLayout(row)

        v.addWidget(InfoNote(
            "A empresa demonstrativa “Mercado Oliveira” é fictícia. Os dados servem apenas para você testar "
            "o programa desde o primeiro acesso, sem precisar de arquivos seus.", "info", "Sem dados seus? Use a demonstração"))
        v.addStretch(1)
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
        self.error_label.setText("")
        self.window.on_business_created(b, data["onboarding_mode"])

    def _load_demo(self):
        self.window.load_demo_business()
