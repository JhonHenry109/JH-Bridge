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
                               QPushButton, QScrollArea, QTabWidget, QVBoxLayout, QWidget)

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


def adapters():
    addresses = []
    for iface in QNetworkInterface.allInterfaces():
        if not iface.flags() & QNetworkInterface.IsUp:
            continue
        name = iface.humanReadableName()
        for entry in iface.addressEntries():
            ip = entry.ip().toString()
            if ":" not in ip and entry.ip().toIPv4Address() and private(ip):
                vpn = any(k in name.lower() for k in ("vpn", "tailscale", "wireguard", "zerotier", "tun"))
                virtual = any(k in name.lower() for k in ("virtual", "vethernet", "vmware", "wsl", "docker"))
                addresses.append((2 if virtual else int(vpn), name, ip))
    return sorted(addresses)


def resume_connect(window):
    from pathlib import Path
    if not window.business or not (Path(window.service.db.path).parent / "connect/network.dpapi").exists():
        return
    hub = Connect(window.service, window.business.id, workspace=True)
    config = hub.saved_network()
    if not config:
        return
    window.connect_service = hub
    ips = {ip for _, _, ip in adapters()}
    if config["lan"] not in ips:
        window.show_toast("A rede salva mudou. Clique em Conectar celular para escolher a rede atual.")
        return
    vpn = config["vpn"]
    hub.start(config["lan"], vpn if vpn in ips else "")
    window.connect_button.setText("Connect  ·  ativo")
    if vpn and vpn not in ips:
        window.show_toast("VPN indisponível. O celular pode usar a rede local.")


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
            window.connect_service = Connect(window.service, window.business.id, workspace=True)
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
        options_pane = QScrollArea()
        options_pane.setWidgetResizable(True)
        options_pane.setFrameShape(QScrollArea.NoFrame)
        options_pane.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        controls = QWidget()
        left = QVBoxLayout(controls)
        left.setContentsMargins(0, 0, 6, 0)
        options_pane.setWidget(controls)
        row.addWidget(options_pane, 5)
        row.setSpacing(24)
        lead = note("Onde está o celular?")
        lead.setStyleSheet("font:600 18px 'Segoe UI';color:#25483B")
        left.addWidget(lead)
        self.mode = QComboBox()
        self.mode.addItem("Perto   ·   Mesma rede", False)
        self.mode.addItem("Longe   ·   VPN privada", True)
        self.mode.setMinimumHeight(40)
        left.addWidget(self.mode)
        self.lan = QComboBox()
        self.vpn = QComboBox()
        self.vpn.addItem("Selecione a VPN configurada", "")
        for _, name, ip in adapters():
            for combo in (self.lan, self.vpn):
                combo.addItem(f"{name[:24]}  ·  {ip}", ip)
        for combo, ip in [(self.lan, getattr(self.hub, "lan", "")), (self.vpn, getattr(self.hub, "vpn", ""))]:
            if ip and combo.findData(ip) >= 0:
                combo.setCurrentIndex(combo.findData(ip))
            combo.setMaximumWidth(340)
        self.mode.setCurrentIndex(int(bool(self.vpn.currentData())))
        self.network_note = note("")
        left.addWidget(self.network_note)
        left.addWidget(self.vpn)
        self.adjust = button("Opções de rede e acesso", self.expand)
        left.addWidget(self.adjust)
        self.extra = QWidget()
        options = QVBoxLayout(self.extra)
        options.setContentsMargins(0, 0, 0, 0)
        options.addWidget(note("Endereço local deste PC"))
        options.addWidget(self.lan)
        self.months = QComboBox()
        for n in (1, 3, 6):
            self.months.addItem(f"Gráfico de {n} " + ("mês" if n == 1 else "meses"), n)
        self.months.setCurrentIndex(1)
        options.addWidget(self.months)
        self.details = QCheckBox("Categorias e até 100 movimentos")
        self.files = QCheckBox("Permitir envio de documentos")
        self.browse = QCheckBox("Permitir escolher qualquer mês")
        self.files.setChecked(True)
        self.browse.setChecked(True)
        for w in (self.details, self.files, self.browse):
            options.addWidget(w)
        self.extra.hide()
        left.addWidget(self.extra)
        self.allowed = [self.hub.scope]
        self.share = button("Escolher negócios", self.choose)
        left.addWidget(self.share)
        self.summary = note("")
        left.addWidget(self.summary)
        left.addStretch(1)
        self.pair = button("Vincular outro celular", self.invite)
        self.pair.setObjectName("connectPrimary")
        left.addWidget(self.pair)
        self.toggle = button("", self.activate)
        left.addWidget(self.toggle)
        self.mode.currentIndexChanged.connect(self.change_network)
        self.lan.currentIndexChanged.connect(self.change_network)
        self.vpn.currentIndexChanged.connect(self.change_network)
        self.months.currentIndexChanged.connect(self.update_invite)
        for w in (self.details, self.files, self.browse):
            w.toggled.connect(self.update_invite)
        self.network_text()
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
        self.devices = self.list_page("Celulares", "Selecione o celular e abra Permissões para liberar negócios, meses e envios. "
                                     "O acesso dura 180 dias. Revogar preserva a cópia offline.", [("Permissões", self.edit), ("Revogar acesso", self.revoke)])
        self.inbox = self.list_page("Caixa de entrada", "Documentos validados e separados dos lançamentos. "
                                    "Salve uma cópia e use Documentos para conferir o conteúdo antes de importar.",
                                    [("Salvar cópia…", lambda: self.finish(True)),
                                     ("Recusar", lambda: self.finish(False))])
        root.addWidget(note(f"TCP {PORT}   ·   O Connect volta com o Bridge nesta rede. Desative para interromper a reconexão."))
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

    def network_text(self):
        far = self.mode.currentData()
        self.vpn.setVisible(far)
        self.network_note.setText(
            "Use uma VPN privada já configurada nos dois aparelhos. Atualize o celular por perto uma vez para salvar o acesso remoto."
            if far else "Use o mesmo Wi-Fi ou roteador do computador. O aparelho fica salvo após a autorização.")

    def expand(self):
        self.extra.setVisible(self.extra.isHidden())
        self.adjust.setText("Opções de rede e acesso" if self.extra.isHidden() else "Ocultar opções")

    def update_invite(self):
        if self.hub.invite:
            self.invite()
        else:
            self.refresh()

    def quick_connect(self):
        if not self.hub.running:
            self.activate()
        if self.hub.running and not any(d["expires"] > time.time() for d in self.hub.devices.copy().values()):
            self.invite()

    def change_network(self):
        self.network_text()
        if self.mode.currentData() and not self.vpn.currentData():
            self.hub.cancel()
            self.refresh()
            return
        if self.mode.currentData() and self.lan.currentData() == self.vpn.currentData():
            self.info.setText("Escolha um endereço de VPN diferente da rede local.")
            self.hub.cancel()
            self.refresh()
            return
        self.activate(reconfigure=True)
        if self.hub.running and not self.hub.devices:
            self.invite()

    def activate(self, checked=False, *, reconfigure=False):
        hub = self.hub
        try:
            if hub.running and not reconfigure:
                hub.remember(False)
                hub.stop()
            elif self.lan.currentData():
                lan = self.lan.currentData()
                vpn = self.vpn.currentData() if self.mode.currentData() else ""
                if hub.running and (hub.lan, hub.vpn) != (lan, vpn):
                    hub.stop()
                if not hub.running:
                    hub.start(lan, vpn)
                if hub.devices:
                    hub.remember()
        except Exception:
            QMessageBox.warning(self, "Conexão indisponível", "Confira a rede privada e a porta. "
                                "Use endereços diferentes para rede local e VPN.")
        self.refresh()

    def choose(self, checked=False, *, did=None):
        hub = self.hub
        device = hub.devices.get(did)
        if did and not device:
            return
        home = device["home"] if device else hub.scope
        allowed = device["allowed"] if device else self.allowed
        dlg = QDialog(self)
        dlg.setWindowTitle("Permissões do celular")
        dlg.resize(415, 370)
        box = QVBoxLayout(dlg)
        box.addWidget(note("Quais negócios o celular pode consultar? O negócio do primeiro vínculo fica selecionado."))
        choices = QListWidget()
        for scope, name in hub.choices().items():
            self.item(choices, name, scope)
            item = choices.item(choices.count()-1)
            item.setCheckState(Qt.Checked if scope in allowed else Qt.Unchecked)
            if scope == home:
                item.setFlags(item.flags() & ~Qt.ItemIsEnabled)
        box.addWidget(choices)
        browse = QCheckBox("Permitir escolher qualquer mês")
        files = QCheckBox("Permitir envio de documentos")
        browse.setChecked(device["browse"] if device else self.browse.isChecked())
        files.setChecked(device["files"] if device else self.files.isChecked())
        box.addWidget(browse)
        box.addWidget(files)
        box.addWidget(note("As permissões valem para todos os negócios marcados. No celular, toque em Atualizar."))
        box.addWidget(button("Salvar permissões", dlg.accept))
        if dlg.exec():
            selected = [choices.item(i).data(Qt.UserRole) for i in range(choices.count())
                        if choices.item(i).checkState() == Qt.Checked]
            if did:
                try:
                    hub.permissions(did, selected, browse.isChecked(), files.isChecked())
                    self.refresh()
                except Exception:
                    QMessageBox.warning(self, "Permissões", "Não foi possível atualizar este vínculo.")
            else:
                self.allowed = selected
                self.browse.setChecked(browse.isChecked())
                self.files.setChecked(files.isChecked())
                self.update_invite()

    def edit(self):
        item = self.devices.currentItem()
        if item:
            self.choose(did=item.data(Qt.UserRole))

    def invite(self):
        data = self.hub.qr(self.months.currentData(), self.details.isChecked(), self.files.isChecked(),
                           allowed=self.allowed, browse=self.browse.isChecked())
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
        self.toggle.setEnabled(hub.running or bool(self.lan.count() and (not self.mode.currentData()
                               or self.vpn.currentData() and self.lan.currentData() != self.vpn.currentData())))
        self.owner.connect_button.setText("Connect  ·  ativo" if hub.running else "Conectar celular")
        far = self.mode.currentData()
        ready = not far or (self.vpn.currentData() and self.lan.currentData() != self.vpn.currentData())
        for combo in (self.lan, self.vpn, self.mode):
            combo.setEnabled(not pending)
        self.pair.setVisible(not current and hub.running)
        self.pair.setEnabled(bool(hub.running and ready and not current))
        self.pair.setText("Vincular outro celular" if devices else "Gerar QR")
        self.share.setText("Escolher negócios   ·   " + ("1 selecionado" if len(self.allowed) == 1
                                                        else f"{len(self.allowed)} selecionados"))
        self.summary.setText("Novo vínculo   ·   " +
                             ("Todos os meses" if self.browse.isChecked() else "Último mês") +
                             ("   ·   Envio permitido" if self.files.isChecked() else "   ·   Sem envio") +
                             ("   ·   Movimentos" if self.details.isChecked() else "   ·   Resumo e metas"))
        for w in (self.months, self.details, self.files, self.browse, self.share):
            w.setEnabled(not pending and (hub.workspace or not current))
        self.no.setVisible(bool(current))
        self.yes.setVisible(bool(pending))
        if pending:
            self.code = pending["code"]
            self.visual.setText("Confira no celular\n\n" + self.code)
            self.info.setText("Autorize apenas se os dois códigos forem idênticos.")
        elif not ready:
            self.visual.setText("Conexão de longe")
            self.info.setText("Escolha a VPN do PC com endereço diferente da rede local.")
        elif current:
            self.info.setText(f"Leia no JH Bridge Mobile. Expira em {int(current['until']-time.monotonic())} s.")
        else:
            self.visual.setText(("Pronto para conectar" if devices else "Rede ativa") if hub.running else "Connect desativado")
            self.info.setText(f"Abra o app no aparelho salvo. Rede local  ·  {hub.lan}" if hub.running and devices else
                              "Gere um QR para conectar o primeiro aparelho." if hub.running else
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
                label += f"  ·  {len(d['allowed'])} negócio(s)" + ("  ·  Escolha de mês" if d["browse"] else "")
                self.item(self.devices, label, did)
            if self.devices.count():
                self.devices.setCurrentRow(0)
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
