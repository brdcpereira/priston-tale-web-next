"""Items waiting at the Item Distributor NPC (rsLoadPostBox).

One text file per account, ``postbox/<account>.dat``, one item per line:
    <character or *> <item code> [job] ["message"]
To send an item:
    python3 -m server.postbox <data_root> <account> <character or *> <item code> [job] [message]
For the item MONEY the job field is the amount of gold.
EXP, potion amounts and pass codes of the original are not handled.
"""

from __future__ import annotations

import os
import shlex
import sys
from pathlib import Path
from typing import NamedTuple

from .storage import validate_character_name

# ponytail: no lock, a CLI add racing a delivery can lose one of the two
# writes; lock the file if a web shop ever feeds this.


class Post(NamedTuple):
    line: str
    item: str
    job: int
    message: str


def _path(data_root: str | Path, account: str) -> Path:
    if not validate_character_name(account):
        raise ValueError(f"invalid account name: {account!r}")
    return Path(data_root) / "postbox" / f"{account.lower()}.dat"


def _lines(data_root: str | Path, account: str) -> list[str]:
    try:
        return _path(data_root, account).read_text("utf-8").splitlines()
    except FileNotFoundError:
        return []


def pending(data_root: str | Path, account: str, character: str) -> list[Post]:
    posts = []
    for line in _lines(data_root, account):
        try:
            words = shlex.split(line)
            if len(words) < 2 or words[0] not in ("*", character):
                continue
            job = int(words[2]) if len(words) > 2 else 0
        except ValueError:
            continue  # hand-edited line that does not parse
        message = words[3] if len(words) > 3 else ""
        posts.append(Post(line, words[1], job, message))
    return posts


def _write(data_root: str | Path, account: str, lines: list[str]) -> None:
    path = _path(data_root, account)
    path.parent.mkdir(exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text("".join(f"{line}\n" for line in lines), "utf-8")
    if os.geteuid() == 0:  # the CLI run as root must not lock the server out
        owner = os.stat(data_root)
        for target in (path.parent, temporary):
            os.chown(target, owner.st_uid, owner.st_gid)
    os.replace(temporary, path)


def add(
    data_root: str | Path,
    account: str,
    character: str,
    item: str,
    job: int = 0,
    message: str = "",
) -> None:
    line = shlex.join([character, item, str(job), message])
    _write(data_root, account, _lines(data_root, account) + [line])


def take(data_root: str | Path, account: str, post: Post) -> None:
    lines = _lines(data_root, account)
    lines.remove(post.line)
    _write(data_root, account, lines)


if __name__ == "__main__":
    if not 5 <= len(sys.argv) <= 7:
        sys.exit(__doc__)
    root, account, character, item, *rest = sys.argv[1:]
    add(root, account, character, item, int(rest[0]) if rest else 0, *rest[1:])
    print("\n".join(_lines(root, account)))
