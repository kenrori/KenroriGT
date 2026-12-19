"""Local installation receipts. Game files and old .bak files never grant ownership."""
from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
import unicodedata
from pathlib import Path

from .project import Project, digest, game_key


def conflict(item):
    raise ValueError(f"Xung đột: {item}. Hãy sao lưu, kiểm tra bản game sạch và nhật ký cài đặt. "
                     "Không dùng bản sao lưu của bản game khác.")


def sha(data):
    return None if data is None else hashlib.sha256(data).hexdigest()


def read(path):
    return path.read_bytes() if path.is_file() else None


def atomic(path, data):
    if data is None:
        path.unlink()
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        tmp = Path(stream.name)
        try:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        except BaseException:
            stream.close()
            tmp.unlink(missing_ok=True)
            raise
    try:
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def checked(root, rel):
    if not rel or ":" in rel or "\\" in rel or rel.startswith("/"):
        raise ValueError(f"Đường dẫn không an toàn: {rel}")
    path = root
    for part in rel.split("/"):
        path /= part
        if (not part or part.endswith((" ", ".")) or part.casefold() in {"save", "saves"}
                or path.is_symlink() or path.resolve() != path):
            raise ValueError(f"Đường dẫn không an toàn: {rel}")
    if path.exists() and not path.is_file():
        conflict(rel)
    return path


class Installation:
    """One active patch per installation. Keep immutable originals across updates."""

    def __init__(self, proj: Project, *, check_owner=True):
        self.root = Path(proj.root).resolve(strict=True)
        if not re.fullmatch(r"[\w-]+", proj.target_lang) or not re.fullmatch(r"[\w-]+", proj.source_lang):
            conflict("mã ngôn ngữ")
        self.key = game_key(self.root, proj.engine)
        if proj.installation and proj.installation != self.key:
            conflict("khác game")
        home = Path(os.environ.get("KENRORIGT_HOME", Path.home() / ".kenrorigt"))
        self.store = home / "installs" / digest(os.path.normcase(str(self.root)))
        self.receipt = self.store / "active.json"
        self.pending = self.store / "pending.json"
        if self.pending.exists():
            conflict("lần cài trước bị gián đoạn")
        self.snapshot = read(self.receipt)
        record = json.loads(self.snapshot) if self.snapshot is not None else {}
        if self.snapshot is not None and (record.get("schema") != 1 or record.get("game") != self.key):
            conflict("nhật ký cũ hoặc sai game")
        self.owner = record.get("owner")
        self.project_id = proj.project_id
        if check_owner and self.owner and self.owner != proj.project_id:
            conflict("bản dịch thuộc dự án khác")
        self.files = record.get("files", {})
        self.dirs = record.get("dirs", [])
        self.sources = record.get("sources", {})
        self.build = record.get("build", "")
        self.verify()
        for rel, expected in proj.source_hashes.items():
            if sha(self.original(rel)) != expected:
                conflict(rel)

    def path(self, rel):
        return checked(self.root, rel)

    def verify(self):
        for rel, item in self.files.items():
            if sha(read(self.path(rel))) != item["after"]:
                conflict(rel)
            self.original(rel)
        for rel, expected in self.sources.items():
            if sha(self.original(rel)) != expected:
                conflict(rel)

    def original(self, rel):
        if rel not in self.files:
            return read(self.path(rel))
        expected = self.files[rel]["before"]
        if expected is None:
            return None
        if not all(re.fullmatch("[0-9a-f]{64}", x) for x in (self.build, expected)):
            conflict("nhật ký không hợp lệ")
        data = read(self.store / self.build / expected)
        if sha(data) != expected:
            conflict(f"thiếu hoặc hỏng bản sao lưu {rel}")
        return data

    def selected(self, *groups):
        return [self.path(rel) for rel, item in self.files.items() if item["group"] in groups]

    def apply(self, plan, *, replace=(), groups=("translation",), sources=(), claim=True):
        """Map relative paths to (bytes, group). Restore stale files of renewed groups."""
        if len({unicodedata.normalize("NFC", k.casefold()) for k in plan}) != len(plan):
            conflict("đường dẫn trùng")
        expected = dict(self.sources)
        for rel in sources:
            data = self.original(rel)
            if data is None:
                conflict(rel)
            expected[rel] = sha(data)
        build = self.build or digest([self.key, expected])
        records = self.files.copy()
        dirs = set(self.dirs)
        changes = {}
        backups = {}
        for rel, (data, group) in plan.items():
            path = self.path(rel)
            old = self.files.get(rel)
            before = read(path)
            if (old and old["group"] != group) or (not old and before is not None and rel not in replace):
                conflict(rel)
            if not old and before is not None:
                backups[self.store / build / sha(before)] = before
            records[rel] = {"before": old["before"] if old else sha(before), "after": sha(data), "group": group}
            changes[path] = before, data
            for parent in path.parents:
                if parent == self.root or parent.exists():
                    break
                dirs.add(parent.relative_to(self.root).as_posix())
        for rel, item in self.files.items():
            if item["group"] in groups and rel not in plan:
                path = self.path(rel)
                changes[path] = read(path), self.original(rel)
                del records[rel]
        if not changes:
            return []
        owner = self.project_id if claim and plan else self.owner
        if not any(v["group"] == "translation" for v in records.values()):
            owner = None
        record = dict(schema=1, game=self.key, owner=owner, build=build, sources=expected,
                      dirs=sorted(dirs), files=records)
        self.store.mkdir(parents=True, exist_ok=True)
        try:
            with self.pending.open("x", encoding="utf8") as f:
                json.dump(record, f)
                f.flush()
                os.fsync(f.fileno())
        except FileExistsError:
            conflict("đang cài đặt")
        done = []
        try:
            if read(self.receipt) != self.snapshot:
                conflict("nhật ký vừa thay đổi")
            self.verify()
            for path, data in backups.items():
                if not path.exists():
                    atomic(path, data)
                if read(path) != data:
                    conflict("bản sao lưu")
            for path, (before, after) in changes.items():
                if read(path) != before:
                    conflict(path.name)
                if before != after:
                    atomic(path, after)
                    done.append(path)
                    if read(path) != after:
                        conflict(path.name)
            atomic(self.receipt, json.dumps(record).encode() if records else None)
        except BaseException:
            for path in reversed(done):
                before, after = changes[path]
                if read(path) != after:
                    conflict(path.name)
                atomic(path, before)
            self.pending.unlink()
            self._prune(dirs - set(self.dirs))
            raise
        self.pending.unlink()
        if not records:
            self._prune(dirs)
        return [self.path(rel) for rel in plan] if plan else done

    def _prune(self, dirs):
        for rel in sorted(dirs, key=len, reverse=True):
            path = self.path(rel + "/.empty").parent
            try:
                path.rmdir()  # only empty directories created in this installation
            except OSError:
                pass
