# gerar_updates_s2200.py
import xml.etree.ElementTree as ET
from pathlib import Path

# === CONFIGURAÇÕES ===
PASTA_XML = Path(
    r"C:\Users\itarg\Downloads\macapa-organizados\EDUCACAO"
)  # <- ajuste para a pasta onde estão os XMLs
ARQUIVO_SAIDA = Path("updates_s2200.txt")

# Lista de matrículas alvo
MATRICULAS = {
    # cole_as_matriculas
}


# === FUNÇÕES AUXILIARES ===
def iter_local(root, localname: str):
    """Itera por todos os elementos cujo nome local coincida (ignora namespace)."""
    for el in root.iter():
        tag = el.tag
        if tag.endswith("}" + localname) or tag == localname:
            yield el


def find_first_local(root, localname: str):
    """Retorna o primeiro elemento cujo nome local coincida."""
    for el in iter_local(root, localname):
        return el
    return None


def text_of(el):
    return (el.text or "").strip() if el is not None and el.text else ""


def extrair_dados(xml_path: Path):
    """
    Retorna:
      - set de matrículas encontradas
      - idevento (Id do <evtAdmissao>)
    """
    try:
        tree = ET.parse(xml_path)
        root = tree.getroot()
    except Exception:
        return set(), None

    mats_no_xml = {text_of(el) for el in iter_local(root, "matricula") if text_of(el)}

    idevento = None
    evt_adm = find_first_local(root, "evtAdmissao")
    if evt_adm is not None:
        idevento = evt_adm.attrib.get("Id")

    return mats_no_xml, idevento


def main():
    updates = []
    encontrados = 0
    faltando_id = []

    if not PASTA_XML.exists():
        print(f"ERRO: pasta não encontrada: {PASTA_XML.resolve()}")
        return

    arquivos = sorted(
        [
            p
            for p in PASTA_XML.glob("**/*")
            if p.is_file() and p.suffix.lower() == ".xml"
        ]
    )
    if not arquivos:
        print(f"Nenhum XML encontrado em {PASTA_XML.resolve()}")
        return

    alvo = set(MATRICULAS)

    for xml_path in arquivos:
        mats_no_xml, idevento = extrair_dados(xml_path)

        mats_match = sorted(mats_no_xml & alvo)
        if not mats_match:
            continue

        for mat in mats_match:
            if not idevento:
                faltando_id.append((xml_path.name, mat))
                continue

            sql = f"update esocial.s2200 set idevento='{idevento}' where matricula='{mat}';"
            comentario = f"-- origem: {xml_path.name} | matricula: {mat}"
            updates.append(comentario + "\n" + sql)
            encontrados += 1

    with ARQUIVO_SAIDA.open("w", encoding="utf-8") as f:
        if updates:
            f.write("\n\n".join(updates) + "\n")
        else:
            f.write("-- Nenhum UPDATE gerado.\n")

        if faltando_id:
            f.write("\n-- ATENÇÃO: Registros ignorados por falta de idevento:\n")
            for nome_arq, mat in faltando_id:
                f.write(f"-- arquivo={nome_arq}, matricula={mat}\n")

    print(f"OK! UPDATES gerados: {encontrados}. Arquivo: {ARQUIVO_SAIDA.resolve()}")
    if faltando_id:
        print(f"Aviso: {len(faltando_id)} registro(s) sem idevento.")


if __name__ == "__main__":
    main()
