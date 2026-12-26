"""Converte configurações legadas (INI/NPC/INF) em lote para JSON legível.

O jogo usa um formato de texto com linhas ``*CHAVE valores``, comentários
``//`` e, em alguns arquivos, seções ``[nome]`` e pares ``chave = valor``.
Este script preserva a ordem, as duplicatas e os comentários, tipa os valores
e anota chaves conhecidas com um nome canônico em inglês e uma descrição.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, Sequence

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_INPUT = ROOT / "[project]" / "dist" / "server"
DEFAULT_OUTPUT = ROOT / "data" / "config-json"
DEFAULT_EXTENSIONS = (".ini", ".npc", ".inf")
ENCODINGS = ("utf-8-sig", "utf-8", "cp949", "euc-kr", "latin-1")
SCHEMA_VERSION = 1
INT_RE = re.compile(r"-?\d+")
FLOAT_RE = re.compile(r"-?\d+\.\d+")

KEY_DOCS: dict[str, tuple[str, str]] = {
    # server.ini / hotuk.ini
    "MODE": ("mode", "Modo de execução do jogo (SERVER, WINDOW)."),
    "SCREENSIZE": ("screen_size", "Resolução da janela do cliente."),
    "PLATFORM": ("platform", "Plataforma alvo do cliente."),
    "OFFLINE_MODE": ("offline_mode", "Ativa o modo offline/solo."),
    "OFFLINE_PASSWORDS": (
        "offline_passwords",
        "Usa senhas locais; o primeiro login de um ID define a senha.",
    ),
    "SERVER_CODE": ("server_code", "Código numérico do servidor."),
    "SERVER_NAME": ("server_name", "Nome exibido na lista de servidores."),
    "MAX_USERS": ("max_users", "Máximo de jogadores conectados."),
    "SERVER_AUTOPLAY": (
        "server_autoplay",
        "Deixa o servidor controlar NPCs e monstros.",
    ),
    "SERVER_RECORD_MEM": (
        "server_record_mem",
        "Mantém records em memória.",
    ),
    "ENABLE_PARTYITEM": (
        "enable_partyitem",
        "Permite compartilhar itens na party.",
    ),
    "GM_CHEATS": ("gm_cheats", "Libera comandos de GM."),
    "DISABLE_BLACKLIST": (
        "disable_blacklist",
        "Desativa o envio de blacklist.",
    ),
    "ENABLE_CHRISTMAS": ("enable_christmas", "Ativa eventos de Natal."),
    "CLAN_INGAME": ("clan_ingame", "Ativa o sistema de clã dentro do jogo."),
    "CLAN_MARK_VICE": (
        "clan_mark_vice",
        "Permite que vice-líderes alterem a marca do clã.",
    ),
    "CLAN_MAKE_LEVEL": ("clan_make_level", "Nível mínimo para criar clã."),
    "CLAN_MAKE_MONEY": ("clan_make_money", "Ouro necessário para criar clã."),
    "CLAN_MIN_COUNT": ("clan_min_count", "Membros mínimos do clã."),
    "CLAN_REMOVE_DAYS": ("clan_remove_days", "Dias até remover clã inativo."),
    "CLAN_MAX_OWNERS": ("clan_max_owners", "Máximo de líderes por clã."),
    "CLAN_MAX_VICES": ("clan_max_vices", "Máximo de vice-líderes."),
    "CLAN_MAX_MEMBERS": ("clan_max_members", "Máximo de membros."),
    "SOD_ROOKIE": ("sod_rookie", "Ativa a arena SOD para iniciantes."),
    "SOD_LEVEL": ("sod_level", "Nível mínimo da arena SOD."),
    "SOD_ROOKIE_LEVEL": (
        "sod_rookie_level",
        "Nível mínimo da arena SOD iniciante.",
    ),
    "SOD_FEE_PER_LEVEL": (
        "sod_fee_per_level",
        "Taxa de entrada por nível na SOD.",
    ),
    "SOD_ROOKIE_FEE_PER_LEVEL": (
        "sod_rookie_fee_per_level",
        "Taxa de entrada por nível na SOD iniciante.",
    ),
    "SOD_ANNOUNCE": ("sod_announce", "Anuncia eventos da SOD."),
    "GAME_SERVER": (
        "game_server",
        "Descrição e endereços do servidor de jogo.",
    ),
    "CLAN_SERVER": ("clan_server", "Endereços do servidor de clã."),
    "EVENT_EXPUP": ("event_expup", "Multiplicador de experiência."),
    "ENABLE_SERVER_EXP": (
        "enable_server_exp",
        "Define experiência cumulativa no servidor.",
    ),
    # arquivos de modelo de personagem
    "모양파일": ("model_file", "Arquivo de modelo principal."),
    "정밀모양": ("detail_model", "Modelo detalhado/anexo."),
    "보통모양": ("normal_model", "Modelo normal."),
    "저질모양": ("low_model", "Modelo de baixa qualidade."),
    "파일연결": ("file_link", "Arquivo/modelo vinculado."),
    "연결파일": ("link_file", "Arquivo de conexão."),
    "동작파일": ("motion_file", "Arquivo de animações."),
    "동작모음": ("motion_set", "Conjunto de animações."),
    "서있기동작": ("stand_motion", "Animação de ficar parado."),
    "걷는동작": ("walk_motion", "Animação de caminhada."),
    "뛰는동작": ("run_motion", "Animação de corrida."),
    "타격동작": ("hit_motion", "Animação de golpe."),
    "공격동작": ("attack_motion", "Animação de ataque."),
    "공격동작1": ("attack_motion1", "Animação de ataque alternativa."),
    "죽는동작": ("death_motion", "Animação de morte."),
    "화면보정": ("screen_correction", "Ajuste de tela/modelo."),
    # NPC e monstros
    "이름": ("name", "Nome do NPC/monstro."),
    "Name": ("name_en", "Nome em inglês."),
    "속성": ("kind", "Tipo/atributo da entidade."),
    "레벨": ("level", "Nível."),
    "크기": ("size", "Tamanho do modelo."),
    "모델크기": ("model_scale", "Escala do modelo."),
    "모델구분": ("model_kind", "Categoria do modelo."),
    "활동시간": ("active_time", "Horário de atividade."),
    "조직": ("organization", "Quantidade mínima/máxima do grupo."),
    "지능": ("intelligence", "Inteligência (1-10)."),
    "품성": ("alignment", "Tendência (Good, Neutral, Evil)."),
    "시야": ("sight", "Distância de percepção; 1M = 27."),
    "생명력": ("life", "Pontos de vida."),
    "생체": ("life_type", "Tipo biológico/corpo."),
    "이동타입": ("move_type", "Tipo de movimento."),
    "이동속도": ("move_speed", "Velocidade de movimento."),
    "이동력": ("move_power", "Força de movimento."),
    "몬스터종족": ("monster_race", "Raça do monstro."),
    "공격력": ("attack_power", "Poder de ataque."),
    "방어력": ("defence", "Defesa."),
    "명중력": ("accuracy", "Precisão do ataque."),
    "공격속도": ("attack_speed", "Velocidade de ataque."),
    "공격범위": ("attack_range", "Alcance do ataque."),
    "기술공격률": ("skill_attack_rate", "Chance de ataque especial."),
    "기술공격력": ("skill_attack_power", "Poder do ataque especial."),
    "기술공격범위": ("skill_attack_range", "Alcance do ataque especial."),
    "기술공격거리": ("skill_attack_distance", "Distância do ataque especial."),
    "특수공격률": ("special_attack_rate", "Chance de ataque especial."),
    "흡수율": ("absorb_rate", "Percentual de dano absorvido."),
    "블럭율": ("block_rate", "Chance de bloqueio com escudo."),
    "스턴율": ("stun_rate", "Chance de atordoar."),
    "경험치": ("experience", "Experiência concedida."),
    "효과음": ("sound_effect", "Código do efeito sonoro."),
    "아이템": ("item", "Item associado."),
    "아이템카운터": ("item_counter", "Quantidade/contador de itens."),
    "추가아이템": ("extra_item", "Item adicional."),
    "물약보유수": ("potion_count", "Poções carregadas."),
    "물약보유률": ("potion_rate", "Chance de carregar poção."),
    "번개": ("lightning_resist", "Resistência a raio."),
    "얼음": ("ice_resist", "Resistência a gelo."),
    "불": ("fire_resist", "Resistência a fogo."),
    "독": ("poison_resist", "Resistência a veneno."),
    "매직": ("magic_resist", "Resistência mágica."),
    "끝": ("end", "Marcador de fim de bloco."),
    # complementos de modelo, monstros, lojas e eventos
    "구별코드": ("kind_code", "Código de distinção/aparência."),
    "두목": ("leader", "Marcador de chefe/líder."),
    "서있기동작1": ("stand_motion1", "Animação de ficar parado (variante 1)."),
    "서있기동작2": ("stand_motion2", "Animação de ficar parado (variante 2)."),
    "기술동작": ("skill_motion", "Animação de habilidade."),
    "기술동작1": ("skill_motion1", "Animação de habilidade (variante 1)."),
    "기술동작2": ("skill_motion2", "Animação de habilidade (variante 2)."),
    "기술동작3": ("skill_motion3", "Animação de habilidade (variante 3)."),
    "표정파일연결": ("face_file_link", "Arquivo de expressões faciais."),
    "보조동작파일": (
        "auxiliary_motion_file",
        "Arquivo de animações auxiliares.",
    ),
    "이벤트아이템": ("event_item", "Item de evento."),
    "계급": ("rank", "Classe/rank da entidade."),
    "죽기동작": ("die_motion", "Animação de morte."),
    "죽는동작1": ("death_motion1", "Animação de morte (variante 1)."),
    "물약먹기동작": ("potion_motion", "Animação de beber poção."),
    "물약먹기동작1": (
        "potion_motion1",
        "Animação de beber poção (variante 1).",
    ),
    "방어구판매": ("armor_sales", "Armaduras vendidas pela loja."),
    "무기판매": ("weapon_sales", "Armas vendidas pela loja."),
    "잡화판매": ("misc_sales", "Itens diversos vendidos pela loja."),
    "골드": ("gold", "Ouro associado."),
    "넉백금지": ("no_knockback", "Impede recuo ao receber dano."),
    "공격동작2": ("attack_motion2", "Animação de ataque (variante 2)."),
    "공격동작3": ("attack_motion3", "Animação de ataque (variante 3)."),
    "보스": ("boss", "Marcador de chefe."),
    "다시시작동작": ("restart_motion", "Animação de reinício."),
    "이벤트매표소": ("event_ticket_office", "Bilheteria de evento."),
    "아이템모두": ("all_items", "Marcador de todos os itens."),
    "대화": ("dialogue", "Texto de diálogo do NPC."),
    "저주기술": ("curse_skill", "Habilidade de maldição."),
    "이벤트코드": ("event_code", "Código do evento."),
    "퀘스트이벤트": ("quest_event", "Evento de quest."),
    "이벤트정보": ("event_info", "Informação do evento."),
    "아이템보관": ("item_storage", "Armazenamento de itens."),
    "예비모델": ("spare_model", "Modelo alternativo/reserva."),
    "울기동작": ("cry_motion", "Animação de choro."),
    "뛰기동작": ("run_motion", "Animação de corrida (variante)."),
    "일어나는동작1": (
        "stand_up_motion1",
        "Animação de levantar (variante 1).",
    ),
    "ARDOR_MONSTER": (
        "ardor_monster",
        "Lista de monstros da arena Ardor (SOD).",
    ),
    "BELATRA_MONSTER": (
        "belatra_monster",
        "Lista de monstros da arena Bellatra (SOD).",
    ),
}


@dataclass
class ParsedConfig:
    entries: list[dict[str, object]] = field(default_factory=list)
    loose_lines: list[dict[str, object]] = field(default_factory=list)
    orphan_comments: list[dict[str, object]] = field(default_factory=list)
    sections: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class KeyDoc:
    key: str
    canonical: str | None
    description: str | None
    count: int
    files: int
    examples: tuple[object, ...]

    @property
    def documented(self) -> bool:
        return self.canonical is not None

    def to_dict(self) -> dict[str, object]:
        return {
            "key": self.key,
            "canonical": self.canonical,
            "description": self.description,
            "documented": self.documented,
            "count": self.count,
            "files": self.files,
            "examples": list(self.examples),
        }


@dataclass(frozen=True)
class ConversionResult:
    index: dict[str, object]
    schema: dict[str, object]
    totals: dict[str, int]
    keys: tuple[KeyDoc, ...]


def tokenize(value: str) -> list[str]:
    tokens: list[str] = []
    current: list[str] = []
    quote: str | None = None
    for char in value:
        if quote is not None:
            if char == quote:
                quote = None
            else:
                current.append(char)
        elif char in "\"'":
            quote = char
        elif char.isspace():
            if current:
                tokens.append("".join(current))
                current = []
        else:
            current.append(char)
    if current:
        tokens.append("".join(current))
    return tokens


def infer_value(token: str) -> object:
    if len(token) > 1 and token[0] == "0" and token[1].isdigit():
        return token
    if INT_RE.fullmatch(token):
        return int(token)
    if FLOAT_RE.fullmatch(token):
        return float(token)
    return token


def key_doc(name: str) -> tuple[str | None, str | None]:
    doc = KEY_DOCS.get(name) or KEY_DOCS.get(name.upper())
    if doc is None:
        return None, None
    return doc


def parse_config(text: str) -> ParsedConfig:
    parsed = ParsedConfig()
    pending: list[str] = []
    section: str | None = None
    for number, line in enumerate(text.splitlines(), start=1):
        stripped = line.strip()
        if not stripped:
            pending = []
            continue
        if stripped.startswith("//") or stripped.startswith(";"):
            pending.append(stripped.lstrip("/; ").strip())
            continue
        if stripped.startswith("[") and "]" in stripped:
            section = stripped[1 : stripped.index("]")].strip()
            parsed.sections.append(section)
            for comment in pending:
                parsed.orphan_comments.append(
                    {"line": number, "text": comment}
                )
            pending = []
            continue
        if stripped.startswith("*"):
            body = stripped[1:]
            parts = body.split(None, 1)
            name = parts[0]
            raw = parts[1].strip() if len(parts) > 1 else ""
            key = "*" + name
        elif "=" in stripped:
            left, right = stripped.split("=", 1)
            key = left.strip()
            name = key
            raw = right.strip()
        else:
            parsed.loose_lines.append(
                {"line": number, "text": stripped}
            )
            pending = []
            continue
        canonical, description = key_doc(name)
        parsed.entries.append(
            {
                "line": number,
                "section": section,
                "key": key,
                "name": name,
                "canonical": canonical,
                "description": description,
                "raw": raw,
                "values": [infer_value(token) for token in tokenize(raw)],
                "comments": pending,
            }
        )
        pending = []
    for comment in pending:
        parsed.orphan_comments.append({"line": 0, "text": comment})
    return parsed


def read_text(path: Path) -> tuple[str, str]:
    raw = path.read_bytes()
    for encoding in ENCODINGS:
        try:
            return raw.decode(encoding), encoding
        except UnicodeDecodeError:
            continue
    return raw.decode("latin-1"), "latin-1"


def config_format(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix == ".npc":
        return "npc"
    if suffix == ".inf":
        return "inf"
    return "ini"


def _source_files(
    inputs: Sequence[Path], extensions: Sequence[str]
) -> list[tuple[Path, Path]]:
    wanted = {extension.lower() for extension in extensions}
    found: list[tuple[Path, Path]] = []
    for entry in inputs:
        if entry.is_file():
            if entry.suffix.lower() in wanted:
                found.append((entry, entry.parent))
        elif entry.is_dir():
            for path in sorted(entry.rglob("*")):
                if path.is_file() and path.suffix.lower() in wanted:
                    found.append((path, entry))
    return found


def convert_paths(
    inputs: Sequence[Path],
    output: Path,
    *,
    extensions: Sequence[str] = DEFAULT_EXTENSIONS,
    limit: int = 0,
    dry_run: bool = False,
) -> ConversionResult:
    sources = _source_files(inputs, extensions)
    if limit > 0:
        sources = sources[:limit]
    multi = len(inputs) > 1
    index_files: list[dict[str, object]] = []
    errors: list[dict[str, object]] = []
    key_counts: Counter[str] = Counter()
    key_files: dict[str, set[str]] = {}
    key_examples: dict[str, list[object]] = {}
    entry_total = 0
    for source, root in sources:
        try:
            text, encoding = read_text(source)
        except OSError as error:
            errors.append({"source": str(source), "error": str(error)})
            continue
        parsed = parse_config(text)
        try:
            relative = source.relative_to(root)
        except ValueError:
            relative = Path(source.name)
        target = output / relative
        if multi and root.name:
            target = output / root.name / relative
        target = target.with_suffix(target.suffix + ".json")
        unknown_names: set[str] = set()
        for entry in parsed.entries:
            name = entry["name"]
            assert isinstance(name, str)
            if entry["canonical"] is None:
                unknown_names.add(name)
        unknown = sorted(unknown_names)
        document = {
            "version": SCHEMA_VERSION,
            "source": source.as_posix(),
            "format": config_format(source),
            "encoding": encoding,
            "sections": parsed.sections,
            "entries": parsed.entries,
            "loose_lines": parsed.loose_lines,
            "orphan_comments": parsed.orphan_comments,
        }
        if not dry_run:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(
                json.dumps(document, indent=2, ensure_ascii=False) + "\n",
                encoding="utf-8",
            )
        index_files.append(
            {
                "source": source.as_posix(),
                "output": target.as_posix(),
                "format": document["format"],
                "encoding": encoding,
                "entries": len(parsed.entries),
                "unknown_keys": unknown,
            }
        )
        entry_total += len(parsed.entries)
        for entry in parsed.entries:
            name = entry["name"]
            assert isinstance(name, str)
            key_counts[name] += 1
            key_files.setdefault(name, set()).add(source.as_posix())
            examples = key_examples.setdefault(name, [])
            values = entry["values"]
            assert isinstance(values, list)
            if values and len(examples) < 3:
                for value in values:
                    if value not in examples:
                        examples.append(value)
    schema_keys = []
    key_docs: list[KeyDoc] = []
    for name in sorted(
        key_counts, key=lambda key: (-key_counts[key], key)
    ):
        canonical, description = key_doc(name)
        doc = KeyDoc(
            key=name,
            canonical=canonical,
            description=description,
            count=key_counts[name],
            files=len(key_files[name]),
            examples=tuple(key_examples[name]),
        )
        key_docs.append(doc)
        schema_keys.append(doc.to_dict())
    totals = {
        "files": len(index_files),
        "entries": entry_total,
        "errors": len(errors),
        "documented_keys": sum(1 for doc in key_docs if doc.documented),
        "unknown_keys": sum(1 for doc in key_docs if not doc.documented),
    }
    index = {
        "version": SCHEMA_VERSION,
        "inputs": [entry.as_posix() for entry in inputs],
        "extensions": list(extensions),
        "totals": totals,
        "files": index_files,
        "errors": errors,
    }
    schema = {
        "version": SCHEMA_VERSION,
        "description": (
            "Chaves encontradas nas configurações; canonical/description "
            "documentam o significado conhecido."
        ),
        "keys": schema_keys,
    }
    if not dry_run:
        output.mkdir(parents=True, exist_ok=True)
        (output / "index.json").write_text(
            json.dumps(index, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        (output / "schema.json").write_text(
            json.dumps(schema, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
    return ConversionResult(
        index=index,
        schema=schema,
        totals=totals,
        keys=tuple(key_docs),
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="config_to_json.py",
        description=(
            "Converte arquivos de configuração legados para JSON legível"
        ),
    )
    parser.add_argument(
        "--input",
        action="append",
        type=Path,
        default=None,
        help=f"arquivo ou diretório (padrão: {DEFAULT_INPUT})",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT,
        help=f"diretório de saída (padrão: {DEFAULT_OUTPUT})",
    )
    parser.add_argument(
        "--extensions",
        default=",".join(DEFAULT_EXTENSIONS),
        help="extensões separadas por vírgula",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=0,
        help="converte apenas os N primeiros arquivos (0 = todos)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="analisa sem escrever os JSON",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    inputs = args.input or [DEFAULT_INPUT]
    extensions = tuple(
        extension.strip()
        for extension in args.extensions.split(",")
        if extension.strip()
    )
    result = convert_paths(
        inputs,
        args.output,
        extensions=extensions,
        limit=args.limit,
        dry_run=args.dry_run,
    )
    totals = result.totals
    print(
        f"{totals['files']} arquivos, {totals['entries']} entradas, "
        f"{totals['documented_keys']} chaves documentadas, "
        f"{totals['unknown_keys']} desconhecidas, "
        f"{totals['errors']} erros"
    )
    return 0 if not totals["errors"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
