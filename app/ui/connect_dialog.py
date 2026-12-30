"""Gerenciamento local de vínculos. Nenhum comando administrativo na rede."""
import time
from datetime import datetime
from io import BytesIO

import qrcode
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QPixmap
from PySide6.QtNetwork import QNetworkInterface
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QFileDialog, QHBoxLayout,
                               QLabel, QListWidget, QListWidgetItem, QMessageBox,
                               QPushButton, QTabWidget, QVBoxLayout, QWidget)

from app.connect.server import Connect, PORT, private


def note(text):
    w = QLabel(text)
    w.setTextFormat(Qt.PlainText)
    w.setWordWrap(True)
    return w


def button(text, slot):
    w = QPushButton(text)
    w.setAutoDefault(False)
    w.setCursor(Qt.PointingHandCursor)
    w.setMinimumHeight(34)
    w.clicked.connect(slot)
    return w


class ConnectDialog(QDialog):
    def __init__(self, window):
        super().__init__(window)
        self.setWindowTitle("JH Bridge  /  Dispositivos")
        self.resize(794, 612)
        self.setStyleSheet("""
            QTabWidget::pane { background: #fffefa; border: 1px solid #dadfd6; }
            QTabBar::tab { padding: 9px 16px; color: #25483b; background:#eeeee6; }
            QTabBar::tab:selected { color: white; background: #25483b; }
            QPushButton { padding: 4px 10px; background: #f8f8f4; color: #25483b;
                          border:1px solid #b0bfae; border-radius:4px; }
            QPushButton:hover, QPushButton:focus { background: #e4ede3; border-color: #25483b; }
            QPushButton:disabled { color: #666d64; border-color:#dadfd6; }
            QPushButton#connectPrimary:enabled { color: white; background:#25483b; }
            QPushButton#connectPrimary:hover { background:#34634e; }
        """)
        if not window.connect_service:
            window.connect_service = Connect(window.service, window.business.id)
        self.hub = window.connect_service
        self.owner = window
        self.code = None
        self.last = None
        root = QVBoxLayout(self)
        root.setContentsMargins(26, 22, 26, 20)
        title = note("Bridge Connect")
        title.setStyleSheet("color:#25483B;font:600 26px 'Segoe UI';")
        root.addWidget(title)
        root.addWidget(note(window.business.name + "   /   Consulta privada no Android"))
        self.tabs = QTabWidget()
        root.addWidget(self.tabs, 1)
        panel = QWidget()
        self.tabs.addTab(panel, "Conexão")
        row = QHBoxLayout(panel)
        row.setContentsMargins(15, 14, 15, 14)
        left = QVBoxLayout()
        row.addLayout(left, 5)
        row.setSpacing(24)
        left.addWidget(note("Rede local deste computador"))
        self.lan = QComboBox()
        self.vpn = QComboBox()
        self.vpn.addItem("Sem conexão remota", "")
        for iface in QNetworkInterface.allInterfaces():
            if not iface.flags() & QNetworkInterface.IsUp:
                continue
            for addr in iface.addressEntries():
                ip = addr.ip().toString()
                if ":" not in ip and addr.ip().toIPv4Address() and private(ip):
                    for combo in (self.lan, self.vpn):
                        combo.addItem(f"{iface.humanReadableName()[:19]}  ·  {ip}", ip)
        for combo, ip in [(self.lan, getattr(self.hub, "lan", "")), (self.vpn, getattr(self.hub, "vpn", ""))]:
            if ip and combo.findData(ip) >= 0:
                combo.setCurrentIndex(combo.findData(ip))
            combo.setMaximumWidth(340)
        left.addWidget(self.lan)
        left.addWidget(note("VPN privada já configurada (opcional)"))
        left.addWidget(self.vpn)
        self.toggle = button("", self.activate)
        self.toggle.setObjectName("connectPrimary")
        left.addWidget(self.toggle)
        left.addSpacing(9)
        left.addWidget(note("Compartilhar com o próximo celular"))
        self.months = QComboBox()
        for n in (1, 3, 6):
            self.months.addItem("Somente o último mês com registros" if n == 1 else f"Histórico de {n} meses", n)
        self.months.setCurrentIndex(1)
        left.addWidget(self.months)
        self.details = QCheckBox("Categorias e até 100 movimentos")
        self.files = QCheckBox("Permitir envio de documentos")
        left.addWidget(self.details)
        left.addWidget(self.files)
        left.addWidget(note("Inclui resumo, diagnóstico e metas. Comparações podem citar o mês anterior."))
        self.pair = button("Conectar celular", self.invite)
        self.pair.setObjectName("connectPrimary")
        left.addWidget(self.pair)
        right = QVBoxLayout()
        row.addLayout(right, 5)
        self.visual = note("")
        self.visual.setMinimumWidth(320)
        self.visual.setAlignment(Qt.AlignCenter)
        self.visual.setStyleSheet("background:#F7F6F0;color:#25483B;font:600 22px 'Segoe UI';padding:6px")
        right.addWidget(self.visual, 1)
        self.info = note("")
        self.info.setMinimumWidth(315)
        right.addWidget(self.info)
        checks = QHBoxLayout()
        self.yes = button("Códigos iguais · Autorizar", lambda: self.hub.decide(self.code, True))
        self.no = button("Cancelar", self.hub.cancel)
        checks.addWidget(self.yes)
        checks.addWidget(self.no)
        right.addLayout(checks)
        self.devices = self.list_page("Celulares", "Cada vínculo vale por 180 dias. Revogar impede novas consultas. "
                                     "A cópia offline continua no aparelho.", [("Revogar acesso", self.revoke)])
        self.inbox = self.list_page("Caixa de entrada", "Documentos validados e separados dos lançamentos. "
                                    "Salve uma cópia e use Documentos para conferir o conteúdo antes de importar.",
                                    [("Salvar cópia…", lambda: self.finish(True)),
                                     ("Recusar", lambda: self.finish(False))])
        root.addWidget(note(f"TCP {PORT}   ·   Use somente redes privadas. Fechar o programa interrompe a conexão."))
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.start(500)
        self.refresh()

    def list_page(self, name, help_text, actions):
        page = QWidget()
        self.tabs.addTab(page, name)
        box = QVBoxLayout(page)
        box.addWidget(note(help_text))
        view = QListWidget()
        box.addWidget(view)
        row = QHBoxLayout()
        for text, slot in actions:
            row.addWidget(button(text, slot))
        box.addLayout(row)
        return view

    def activate(self):
        try:
            if self.hub.running:
                self.hub.stop()
            else:
                self.hub.start(self.lan.currentData(), self.vpn.currentData())
        except Exception:
            QMessageBox.warning(self, "Conexão indisponível", "Confira os adaptadores privados, a data do PC e a porta. "
                                "Use endereços diferentes para rede local e VPN.")
        self.refresh()

    def invite(self):
        data = self.hub.qr(self.months.currentData(), self.details.isChecked(), self.files.isChecked())
        buf = BytesIO()
        qrcode.make(data, box_size=4).save(buf, format="PNG")
        img = QPixmap()
        img.loadFromData(buf.getvalue())
        self.visual.setPixmap(img)
        self.refresh()

    def refresh(self):
        hub = self.hub
        with hub.lock:
            pending = hub.pending
            current = pending or hub.invite
            if current and time.monotonic() >= current["until"]:
                hub.cancel()
                current = pending = None
            devices = dict(hub.devices)
        self.toggle.setText("Desativar Connect" if hub.running else "Ativar nesta rede")
        self.toggle.setEnabled(hub.running or bool(self.lan.count()))
        self.owner.connect_button.setText("Connect  ·  ativo" if hub.running else "Conectar celular")
        for combo in (self.lan, self.vpn):
            combo.setEnabled(not hub.running)
        self.pair.setEnabled(hub.running and not current)
        for w in (self.months, self.details, self.files):
            w.setEnabled(not current)
        self.no.setVisible(bool(current))
        self.yes.setVisible(bool(pending))
        if pending:
            self.code = pending["code"]
            self.visual.setText("Confira no celular\n\n" + self.code)
            self.info.setText("Autorize apenas se os dois códigos forem idênticos.")
        elif current:
            self.info.setText(f"Leia no JH Bridge Mobile. Expira em {int(current['until']-time.monotonic())} s.")
        else:
            self.visual.setText("Conexão ativa" if hub.running else "Connect desativado")
            self.info.setText("Gere um código para vincular outro celular." if hub.running else
                              "Escolha uma rede privada para iniciar." if self.lan.count() else
                              "Conecte o PC a uma rede privada e reabra esta janela.")
        files = hub.inbox.pending(hub.scope)
        if self.last != (devices, files):
            self.last = (devices, files)
            self.devices.clear()
            self.inbox.clear()
            for did, d in devices.items():
                until = datetime.fromtimestamp(d["expires"]).strftime("%d/%m/%Y")
                label = f"Android  ·  {did[:8]}     Até {until}     {d['months']} mês(es)"
                if d["details"]:
                    label += "  ·  Movimentos"
                if d["files"]:
                    label += "  ·  Envio"
                self.item(self.devices, label, did)
            for i, name, size in files:
                self.item(self.inbox, f"{name}    ·    Recebido, aguardando revisão", i)
            self.tabs.setTabText(1, f"Celulares ({len(devices)})")
            self.tabs.setTabText(2, f"Caixa de entrada ({len(files)})")

    @staticmethod
    def item(view, label, key):
        item = QListWidgetItem(label, view)
        item.setData(Qt.UserRole, key)

    def revoke(self):
        item = self.devices.currentItem()
        if item and QMessageBox.question(self, "Revogar", "Interromper o acesso deste aparelho?") == QMessageBox.Yes:
            self.hub.revoke(item.data(Qt.UserRole))
            self.refresh()

    def finish(self, save):
        item = self.inbox.currentItem()
        if not item:
            return
        folder = QFileDialog.getExistingDirectory(self, "Salvar cópia fora da caixa protegida") if save else None
        if save and not folder:
            return
        if not save and QMessageBox.question(self, "Recusar", "Descartar o arquivo recebido?") != QMessageBox.Yes:
            return
        try:
            self.hub.inbox.finish(self.hub.scope, item.data(Qt.UserRole), folder)
        except Exception:
            QMessageBox.warning(self, "Arquivo preservado", "Não foi possível salvar. Confira a pasta ou nome repetido.")
        self.refresh()

    def done(self, result):
        self.timer.stop()
        self.hub.cancel()
        super().done(result)
