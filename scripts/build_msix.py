"""Empacota a pasta Windows para teste estrutural ou envio ao Partner Center."""
import argparse
import hashlib
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from xml.sax.saxutils import escape, quoteattr

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app import __version__


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--source", type=Path, required=True, help="Diretório JH-Bridge do pacote portátil")
    cli.add_argument("--out", type=Path, required=True, help="Pasta de saída fora da origem")
    cli.add_argument("--sdk", type=Path, required=True, help="Pasta x64 de MakeAppx.exe")
    cli.add_argument("--test", action="store_true", help="Identidade fictícia para validar o formato")
    cli.add_argument("--name", help="Package/Identity/Name")
    cli.add_argument("--publisher", help="Package/Identity/Publisher")
    cli.add_argument("--display", help="Publisher display name")
    cli.add_argument("--title", default="JH Bridge", help="Nome reservado do produto")
    cli.add_argument("--version", default=__version__.split("-")[0] + ".0")
    opt = cli.parse_args()
    if opt.test:
        if any((opt.name, opt.publisher, opt.display)):
            cli.error("O teste não aceita dados do Partner Center.")
        opt.name, opt.publisher = "JHBridge.Preview", "CN=JH Bridge Preview"
        opt.display, opt.title = "Ensaio local", "JH Bridge Preview"
    elif not all((opt.name, opt.publisher, opt.display, opt.title)):
        cli.error("Informe os dados exatos da identidade reservada ou use --test.")
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+\.0", opt.version):
        cli.error("Informe uma versão da Store terminada em .0.")
    source, out = opt.source.resolve(), opt.out.resolve()
    if out.is_relative_to(source) or not (source / "JH-Bridge.exe").is_file():
        cli.error("Confira a pasta portátil e a pasta de saída.")
    out.mkdir(parents=True, exist_ok=True)
    package = out / ("JH-Bridge-TESTE-NAO-INSTALAR.msix" if opt.test else f"JH-Bridge-{opt.version}-Store.msix")
    if package.exists():
        cli.error("Já existe um pacote com esse nome.")
    tool = opt.sdk.resolve() / "makeappx.exe"
    manifest = f"""<?xml version="1.0" encoding="utf-8"?>
<Package xmlns="http://schemas.microsoft.com/appx/manifest/foundation/windows10"
 xmlns:uap="http://schemas.microsoft.com/appx/manifest/uap/windows10"
 xmlns:rescap="http://schemas.microsoft.com/appx/manifest/foundation/windows10/restrictedcapabilities"
 IgnorableNamespaces="uap rescap">
 <Identity Name={quoteattr(opt.name)} Publisher={quoteattr(opt.publisher)}
           Version={quoteattr(opt.version)} ProcessorArchitecture="x64"/>
 <Properties>
  <DisplayName>{escape(opt.title)}</DisplayName>
  <PublisherDisplayName>{escape(opt.display)}</PublisherDisplayName>
  <Logo>Assets/StoreLogo.png</Logo>
 </Properties>
 <Resources><Resource Language="pt-br"/></Resources>
 <Dependencies><TargetDeviceFamily Name="Windows.Desktop" MinVersion="10.0.19041.0"
    MaxVersionTested="10.0.22621.0"/></Dependencies>
 <Applications>
  <Application Id="JHBridge" Executable="JH-Bridge.exe" EntryPoint="Windows.FullTrustApplication">
   <uap:VisualElements DisplayName={quoteattr(opt.title)} Description="Gestão de pequenos negócios"
      BackgroundColor="#25483B" Square150x150Logo="Assets/Medium.png" Square44x44Logo="Assets/Small.png"/>
  </Application>
 </Applications>
 <Capabilities><rescap:Capability Name="runFullTrust"/></Capabilities>
</Package>"""
    with tempfile.TemporaryDirectory(dir=out) as temp:
        root = Path(temp)
        stage = root / "stage"
        shutil.copytree(source, stage)
        (stage / "AppxManifest.xml").write_text(manifest, encoding="utf-8")
        (stage / "Assets").mkdir()
        with Image.open(ROOT / "app/resources/icon_256.png") as logo:
            for name, size in (("StoreLogo", 50), ("Medium", 150), ("Small", 44)):
                logo.resize((size, size), Image.Resampling.LANCZOS).save(stage / f"Assets/{name}.png")
        artifact = root / "unsigned.msix"
        subprocess.run([tool, "pack", "/d", stage, "/p", artifact], check=True)
        extracted = root / "check"
        subprocess.run([tool, "unpack", "/p", artifact, "/d", extracted], check=True)
        for path in source.rglob("*"):
            if path.is_file():
                candidate = extracted / path.relative_to(source)
                if candidate.read_bytes() != path.read_bytes():
                    raise ValueError("O conteúdo do MSIX diverge do pacote Windows.")
        artifact.rename(package)
    print("MSIX sem assinatura. SHA-256", hashlib.sha256(package.read_bytes()).hexdigest())


if __name__ == "__main__":
    main()
