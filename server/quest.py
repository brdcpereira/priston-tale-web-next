from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field

from .inventory import InventoryState


@dataclass(frozen=True)
class QuestDefinition:
    quest_id: int
    title: str
    description: str
    giver: str
    target_npc: str = ""
    required_item: int = 0
    required_quest: int = 0
    kill_target: str = ""
    kill_count: int = 0
    reward_money: int = 0
    reward_item: int = 0
    reward_life: int = 0
    reward_mana: int = 0
    reward_stamina: int = 0


QUESTS = {
    1: QuestDefinition(
        1,
        "A Word with Derik",
        "Speak to Derik near the field.",
        giver="Guard",
        target_npc="Derik",
        reward_money=50,
        reward_life=50,
    ),
    2: QuestDefinition(
        2,
        "Tonic for Buma",
        "Bring Buma one Mini Stamina Potion.",
        giver="Buma",
        target_npc="Buma",
        required_item=0x04030100,
        reward_money=30,
        reward_mana=30,
    ),
    3: QuestDefinition(
        3,
        "Supplies for the Guard",
        "Bring the Guard one Mini Life Potion after helping Derik.",
        giver="Derik",
        target_npc="Guard",
        required_item=0x04020100,
        required_quest=1,
        reward_money=40,
        reward_item=0x04030100,
    ),
    4: QuestDefinition(
        4,
        "Buma Trouble",
        "Defeat two Wild Buma near the field.",
        giver="Derik",
        target_npc="Derik",
        required_quest=1,
        kill_target="Wild Buma",
        kill_count=2,
        reward_money=60,
    ),
}


@dataclass
class QuestLog:
    active: dict[int, QuestDefinition] = field(default_factory=dict)
    completed: set[int] = field(default_factory=set)
    kills: dict[int, int] = field(default_factory=dict)

    def available(self, giver: str) -> tuple[QuestDefinition, ...]:
        name = giver.casefold()
        return tuple(
            quest
            for quest_id, quest in sorted(QUESTS.items())
            if quest.giver.casefold() == name
            and quest_id not in self.active
            and quest_id not in self.completed
            and (
                not quest.required_quest
                or quest.required_quest in self.completed
            )
        )

    def active_quests(self) -> tuple[QuestDefinition, ...]:
        return tuple(
            self.active[quest_id] for quest_id in sorted(self.active)
        )

    def accept(self, quest_id: int, giver: str) -> QuestDefinition | None:
        quest = QUESTS.get(quest_id)
        if (
            quest is None
            or quest_id in self.active
            or quest_id in self.completed
            or quest.giver.casefold() != giver.casefold()
            or (
                quest.required_quest
                and quest.required_quest not in self.completed
            )
        ):
            return None
        self.active[quest_id] = quest
        return quest

    def abandon(self, quest_id: int) -> QuestDefinition | None:
        self.kills.pop(quest_id, None)
        return self.active.pop(quest_id, None)

    def progress(self, quest_id: int) -> tuple[int, int]:
        quest = self.active.get(quest_id)
        if quest is None or quest.kill_count <= 0:
            return 0, 0
        return min(self.kills.get(quest_id, 0), quest.kill_count), quest.kill_count

    def record_kill(self, name: str) -> bool:
        wanted = name.casefold()
        changed = False
        for quest_id, quest in self.active.items():
            if (
                not quest.kill_target
                or quest.kill_count <= 0
                or quest.kill_target.casefold() != wanted
            ):
                continue
            current = self.kills.get(quest_id, 0)
            if current < quest.kill_count:
                self.kills[quest_id] = current + 1
                changed = True
        return changed

    def complete(
        self,
        quest_id: int,
        npc_name: str,
        inventory: object,
    ) -> QuestDefinition | None:
        quest = self.active.get(quest_id)
        if quest is None:
            return None
        if (
            quest.target_npc
            and quest.target_npc.casefold() != npc_name.casefold()
        ):
            return None
        if quest.kill_count > 0 and self.kills.get(quest_id, 0) < quest.kill_count:
            return None
        if quest.required_item:
            consume = getattr(inventory, "consume", None)
            if callable(consume):
                consumed = consume(quest.required_item) is not None
            elif callable(inventory):
                consumed = bool(inventory(quest.required_item))
            else:
                consumed = False
            if not consumed:
                return None
        del self.active[quest_id]
        self.kills.pop(quest_id, None)
        self.completed.add(quest_id)
        return quest

    def reset(self) -> None:
        self.active.clear()
        self.completed.clear()
        self.kills.clear()

    def to_state(self) -> dict[str, object]:
        return {
            "active": sorted(self.active),
            "completed": sorted(self.completed),
            "kills": {
                str(quest_id): count
                for quest_id, count in sorted(self.kills.items())
            },
        }

    def load_state(self, state: Mapping[str, object]) -> None:
        self.reset()
        active = state.get("active", [])
        completed = state.get("completed", [])
        kills = state.get("kills", {})
        if isinstance(active, list):
            for quest_id in active:
                if isinstance(quest_id, int) and quest_id in QUESTS:
                    self.active[quest_id] = QUESTS[quest_id]
        if isinstance(completed, list):
            for quest_id in completed:
                if isinstance(quest_id, int) and quest_id in QUESTS:
                    self.completed.add(quest_id)
        if isinstance(kills, Mapping):
            for raw_id, count in kills.items():
                try:
                    quest_id = int(raw_id)
                except (TypeError, ValueError):
                    continue
                if (
                    quest_id in self.active
                    and isinstance(count, int)
                    and count > 0
                ):
                    self.kills[quest_id] = count


__all__ = [
    "QUESTS",
    "QuestDefinition",
    "QuestLog",
]
