# gerar_inserts_s2200.py
import xml.etree.ElementTree as ET
from pathlib import Path

# === CONFIGURAÇÕES ===
PASTA_XML = Path(
    r"C:\Users\itarg\Downloads\macapa-organizados\SAUDE"
)  # <- ajuste para a pasta onde estão os XMLs
ARQUIVO_SAIDA = Path("inserts_s2200.txt")

# Lista de matrículas a procurar (exatamente como vêm no XML)
MATRICULAS = {
    # cole_as_matriculas
}

# Mensagem (fixa como no pedido) e valores fixos
EVENTO = "S2200"
STATUS = "P"
CRIADO_POR = 1
ALTERADO_POR = 1
MESSAGE = "201 - Lote processado com sucesso. -"

# Caso não encontre o CNPJ no <localTrabGeral><nrInsc>, usa este valor:
CNPJ_FALLBACK = "05995766000177"


# === FUNÇÕES AUXILIARES PARA LER XML COM NAMESPACES VARIADOS ===
def iter_local(root, localname: str):
    """
    Itera por todos os elementos cujo nome local (ignorando namespace) coincide com `localname`.
    """
    for el in root.iter():
        tag = el.tag
        if tag.endswith("}" + localname) or tag == localname:
            yield el


def find_first_local(root, localname: str):
    """
    Retorna o primeiro elemento cujo nome local coincide com `localname`, ou None.
    """
    for el in iter_local(root, localname):
        return el
    return None


def text_of(el):
    return (el.text or "").strip() if el is not None and el.text else ""


def extrair_cnpj_local_trabalho(root):
    """
    Tenta obter o CNPJ de <localTrabGeral><nrInsc>.
    Caso não consiga, tenta qualquer <nrInsc> de 14 dígitos.
    Caso não ache, retorna CNPJ_FALLBACK.
    """
    # 1) Tentar por hierarquia: localizar <localTrabGeral> e dentro dele <nrInsc>
    for ltg in iter_local(root, "localTrabGeral"):
        for nr in ltg:
            if nr.tag.endswith("}nrInsc") or nr.tag == "nrInsc":
                cand = text_of(nr)
                if cand.isdigit() and len(cand) == 14:
                    return cand

    # 2) Varredura geral por <nrInsc> de 14 dígitos
    for nr in iter_local(root, "nrInsc"):
        cand = text_of(nr)
        if cand.isdigit() and len(cand) == 14:
            return cand

    # 3) Fallback
    return CNPJ_FALLBACK


def extrair_dados(xml_path: Path):
    """
    Lê um único XML e retorna:
      - set de matrículas encontradas no arquivo
      - idevento (Id do <evtAdmissao>)
      - nr_recibo (do bloco retornoEvento/recibo/nrRecibo)
      - cnpj (preferindo localTrabGeral/nrInsc)
    Caso não encontre idevento ou nr_recibo, retorna None nesses campos.
    """
    try:
        tree = ET.parse(xml_path)
        root = tree.getroot()
    except Exception as e:
        return set(), None, None, None  # erro de parse

    # Coletar todas as matrículas do arquivo
    mats_no_xml = {text_of(el) for el in iter_local(root, "matricula") if text_of(el)}

    # idevento: atributo Id do <evtAdmissao ...>
    idevento = None
    evt_adm = find_first_local(root, "evtAdmissao")
    if evt_adm is not None:
        idevento = evt_adm.attrib.get("Id")

    # nr_recibo: dentro do bloco <retornoEvento> ... <recibo> <nrRecibo>
    nr_recibo = None
    ret_evento = find_first_local(root, "retornoEvento")
    if ret_evento is not None:
        # procurar o primeiro <nrRecibo> sob retornoEvento
        for el in ret_evento.iter():
            tag = el.tag
            if tag.endswith("}nrRecibo") or tag == "nrRecibo":
                nr_recibo = text_of(el)
                if nr_recibo:
                    break

    # cnpj (nrInsc do local de trabalho, preferencialmente)
    cnpj = extrair_cnpj_local_trabalho(root)

    return mats_no_xml, idevento, nr_recibo, cnpj


def main():
    inserts = []
    encontrados = 0
    faltando_campos = []

    # Garante que a pasta existe
    if not PASTA_XML.exists() or not PASTA_XML.is_dir():
        print(f"ERRO: pasta não encontrada: {PASTA_XML.resolve()}")
        return

    # Percorre .xml (case-insensitive)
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
        mats_no_xml, idevento, nr_recibo, cnpj = extrair_dados(xml_path)

        # intersecção com a lista de interesse
        mats_match = sorted(mats_no_xml & alvo)
        if not mats_match:
            continue

        # Para cada matrícula que bateu, gera um insert
        for mat in mats_match:
            if not idevento or not nr_recibo:
                faltando_campos.append((xml_path.name, mat, idevento, nr_recibo))
                continue

            # Monta o INSERT
            sql = (
                "insert into esocial.historico "
                "(idevento, evento, status, criado_por, alterado_por, message, cnpj, nr_recibo) values\n"
                f"('{idevento}', '{EVENTO}', '{STATUS}', {CRIADO_POR}, {ALTERADO_POR}, "
                f"'{MESSAGE}', '{cnpj}', '{nr_recibo}');"
            )

            # Comentário com contexto de origem
            comentario = f"-- origem: {xml_path.name} | matricula: {mat}"
            inserts.append(comentario + "\n" + sql)
            encontrados += 1

    # Escreve arquivo de saída
    with ARQUIVO_SAIDA.open("w", encoding="utf-8") as f:
        if inserts:
            f.write("\n\n".join(inserts) + "\n")
        else:
            f.write(
                "-- Nenhum INSERT gerado: nenhuma matrícula-alvo encontrada nos XMLs.\n"
            )

        if faltando_campos:
            f.write(
                "\n-- ATENÇÃO: Registros ignorados por falta de idevento ou nr_recibo:\n"
            )
            for nome_arq, mat, idev, nrr in faltando_campos:
                f.write(
                    f"-- arquivo={nome_arq}, matricula={mat}, idevento={idev}, nr_recibo={nrr}\n"
                )

    print(f"OK! INSERTs gerados: {encontrados}. Arquivo: {ARQUIVO_SAIDA.resolve()}")
    if faltando_campos:
        print(
            f"Aviso: {len(faltando_campos)} registro(s) ignorado(s) por faltar idevento ou nr_recibo. Veja comentários no TXT."
        )


if __name__ == "__main__":
    main()
