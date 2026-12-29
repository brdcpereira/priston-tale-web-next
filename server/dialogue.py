from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass

from .item_requirements import ItemRequirementCatalog
from .quest import QuestDefinition, QuestLog
from .world import WorldNpc, WorldState

TALK_RADIUS = 16384  # same reach as a click (session.MAX_ATTACK_RANGE)
MENU_TEXT = (
    "[1] Greeting  [2] Rumors  [3] Quest  [4] Shop  "
    "[5] Status  [6] Warehouse  [0] Close"
)
COMMANDS = ("npc", "talk", "menu")
GREETINGS = {
    "Guard": "The field is quiet for now. Stay alert.",
    "Buma": "Buma welcomes you. Need something?",
    "Derik": "You carry yourself like a fighter. Good.",
}
RUMORS = (
    "They say the old tower stirs when the moon is high.",
    "Merchants have been avoiding the eastern road.",
)
QUEST_TEXT = "No quests are available yet."


def _distance_sq(
    first: tuple[int, int, int], second: tuple[int, int, int]
) -> int:
    dx = first[0] - second[0]
    dy = first[1] - second[1]
    dz = first[2] - second[2]
    return dx * dx + dy * dy + dz * dz


@dataclass
class NpcDialogue:
    npc_serial: int | None = None
    shop_serial: int | None = None

    def reset(self) -> None:
        self.npc_serial = None
        self.shop_serial = None

    def _select(
        self,
        world: WorldState,
        position: tuple[int, int, int],
        query: str,
    ) -> WorldNpc | None:
        candidates = tuple(
            npc
            for npc in world.nearby(position, TALK_RADIUS)
            if not npc.definition.monster
        )
        if not candidates:
            return None
        if query:
            token = query.split()[0]
            try:
                serial = int(token, 0) & 0xFFFFFFFF
            except ValueError:
                serial = None
            if serial is not None:
                matches = [npc for npc in candidates if npc.serial == serial]
            else:
                name = query.casefold()
                matches = [
                    npc
                    for npc in candidates
                    if npc.definition.name.casefold() == name
                    or name in npc.definition.name.casefold()
                ]
            if not matches:
                return None
            candidates = tuple(matches)
        return min(
            candidates,
            key=lambda npc: (
                _distance_sq(npc.position, position),
                npc.serial,
            ),
        )

    def active_npc(
        self, world: WorldState, position: tuple[int, int, int]
    ) -> WorldNpc | None:
        if self.npc_serial is None:
            return None
        npc = world.get(self.npc_serial)
        if (
            npc is None
            or npc.definition.monster
            or _distance_sq(npc.position, position) > TALK_RADIUS**2
        ):
            self.reset()
            return None
        return npc

    def shop_npc(
        self,
        world: WorldState,
        position: tuple[int, int, int],
        item_code: int | None = None,
    ) -> WorldNpc | None:
        npc = self.active_npc(world, position)
        if npc is not None and self.shop_serial == npc.serial:
            if item_code is None or item_code in npc.definition.shop_items:
                return npc
            return None
        if self.shop_serial is not None:
            return None
        candidates = [
            candidate
            for candidate in world.nearby(position, TALK_RADIUS)
            if candidate.definition.shop_items
            and (
                item_code is None
                or item_code in candidate.definition.shop_items
            )
        ]
        if not candidates:
            return None
        return min(
            candidates,
            key=lambda candidate: (
                _distance_sq(candidate.position, position),
                candidate.serial,
            ),
        )

    def _greeting(self, npc: WorldNpc) -> str:
        return GREETINGS.get(
            npc.definition.name,
            f"{npc.definition.name} nods at you.",
        )

    def _shop(
        self,
        npc: WorldNpc,
        items: ItemRequirementCatalog | None,
    ) -> str:
        if not npc.definition.shop_items:
            return "I have nothing to sell."
        entries = []
        for code in npc.definition.shop_items:
            requirement = items.get(code) if items is not None else None
            if requirement is None:
                entries.append(f"0x{code:08x}")
            else:
                entries.append(
                    f"{requirement.name or requirement.code_name} "
                    f"({requirement.price} gold)"
                )
        return "For sale: " + ", ".join(entries)

    def _quest(
        self,
        npc: WorldNpc,
        quests: QuestLog | None,
    ) -> str:
        if quests is None:
            return QUEST_TEXT
        lines = [
            f"[{quest.quest_id}] {quest.title}"
            for quest in quests.available(npc.definition.name)
        ]
        lines.extend(
            f"*[{quest.quest_id}] {quest.title}"
            + (
                " (%d/%d)" % quests.progress(quest.quest_id)
                if quest.kill_count > 0
                else ""
            )
            for quest in quests.active_quests()
        )
        if not lines:
            lines.append("No quests available.")
        lines.append("Commands: accept <id>, complete <id>, abandon <id>")
        return "; ".join(lines)

    def _quest_action(
        self,
        npc: WorldNpc,
        text: str,
        quests: QuestLog,
        inventory: Callable[[int], object] | None,
        on_complete: Callable[[QuestDefinition], None] | None,
    ) -> str:
        action, _, raw_id = text.partition(" ")
        if not raw_id.strip().isdigit():
            return f"Usage: {action} <id>"
        quest_id = int(raw_id.strip())
        if action == "accept":
            quest = quests.accept(quest_id, npc.definition.name)
            return (
                f"Quest accepted: {quest.title}"
                if quest is not None
                else "Quest unavailable."
            )
        if action == "abandon":
            quest = quests.abandon(quest_id)
            return (
                f"Quest abandoned: {quest.title}"
                if quest is not None
                else "Quest not active."
            )
        if action == "complete":
            if inventory is None:
                return "Inventory unavailable."
            quest = quests.complete(
                quest_id, npc.definition.name, inventory
            )
            if quest is None:
                return "Quest cannot be completed here."
            if on_complete is not None:
                on_complete(quest)
            return f"Quest complete: {quest.title}"
        return "Usage: accept <id>, complete <id>, abandon <id>"

    def _status(self, status: Mapping[str, object] | None) -> str:
        if status is None:
            return "Status is unavailable."
        parts = [
            f"Level {status.get('level', 0)} (job {status.get('job', 0)})",
            f"HP {status.get('life', 0)}/{status.get('life_max', 0)}",
            f"MP {status.get('mana', 0)}/{status.get('mana_max', 0)}",
            f"SP {status.get('stamina', 0)}/{status.get('stamina_max', 0)}",
            f"Weight {status.get('weight', 0)}/{status.get('weight_max', 0)}",
            f"Potion space {status.get('potion_space', 0)}",
            f"Gold {status.get('money', 0)}",
        ]
        attributes = status.get("attributes")
        if isinstance(attributes, Mapping) and attributes:
            parts.append(
                " ".join(
                    f"{str(name)[:3].upper()} {value}"
                    for name, value in sorted(attributes.items())
                )
            )
        equipment = status.get("equipment")
        if isinstance(equipment, Mapping) and equipment:
            parts.append(
                " ".join(
                    f"{str(name).replace('_', ' ').upper()} +{value}"
                    for name, value in sorted(equipment.items())
                    if value
                )
            )
        issues = status.get("issues")
        if isinstance(issues, (tuple, list)) and issues:
            parts.append("Issues: " + ", ".join(str(item) for item in issues))
        return " | ".join(part for part in parts if part)

    def handle(
        self,
        world: WorldState,
        position: tuple[int, int, int],
        message: str | bytes,
        items: ItemRequirementCatalog | None = None,
        status: Mapping[str, object] | None = None,
        quests: QuestLog | None = None,
        inventory: Callable[[int], object] | None = None,
        on_quest_complete: Callable[[QuestDefinition], None] | None = None,
    ) -> tuple[WorldNpc, str] | None:
        text = (
            message.decode("utf-8", "replace")
            if isinstance(message, bytes)
            else message
        ).strip()
        if not text:
            return None
        parts = text.split(maxsplit=1)
        command = parts[0].casefold()
        if command in COMMANDS:
            query = parts[1].strip() if len(parts) > 1 else ""
            npc = self._select(world, position, query)
            if npc is None:
                return None
            self.npc_serial = npc.serial
            return npc, MENU_TEXT
        npc = self.active_npc(world, position)
        if npc is None:
            return None
        action = text.split(maxsplit=1)[0].casefold()
        if quests is not None and action in (
            "accept",
            "complete",
            "abandon",
        ):
            return npc, self._quest_action(
                npc, text, quests, inventory, on_quest_complete
            )
        if text == "0":
            self.reset()
            return npc, "Farewell."
        if text == "1":
            return npc, self._greeting(npc)
        if text == "2":
            return npc, RUMORS[npc.serial % len(RUMORS)]
        if text == "3":
            return npc, self._quest(npc, quests)
        if text == "4":
            self.shop_serial = npc.serial
            return npc, self._shop(npc, items)
        if text == "5":
            return npc, self._status(status)
        if text == "6":
            if not npc.definition.warehouse:
                return npc, "No warehouse here."
            return npc, "Warehouse opened."
        if text.isdigit():
            return npc, "Choose 1-6, or 0 to close."
        return None


__all__ = [
    "COMMANDS",
    "MENU_TEXT",
    "NpcDialogue",
    "TALK_RADIUS",
]
