"""File dự án dịch: danh sách câu thoại trích xuất + bản dịch, lưu dạng JSON."""
from __future__ import annotations

import csv
import hashlib
import json
import os
import tempfile
import uuid
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass, field
from pathlib import Path


def digest(value) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def game_key(root: Path, engine: str) -> str:
    """Bind to the installation, and game metadata when available. Never run game code."""
    stat = root.stat()
    metadata = []
    for rel in {
        "tyrano": ["data/system/Config.tjs", "resources/app/package.json", "package.json"],
        "renpy": ["game/options.rpy"],
        "rpgmaker_mv": ["www/data/System.json", "data/System.json"],
        "rpgmaker_mz": ["www/data/System.json", "data/System.json"],
        "unity": [p.relative_to(root) for p in sorted(root.glob("*_Data/app.info"))],
    }.get(engine, []):
        path = root / rel
        if path.is_file() and path.resolve().is_relative_to(root.resolve()):
            if path.name == "System.json":
                metadata.append(json.loads(path.read_text("utf-8-sig")).get("gameTitle"))
            else:
                metadata.append(hashlib.sha256(path.read_bytes()).hexdigest())
    return digest([engine, stat.st_ino, metadata])


@dataclass
class Entry:
    id: str                       # duy nhất trong dự án
    file: str                     # đường dẫn tương đối tới file gốc
    text: str                     # câu gốc
    translation: str = ""
    speaker: str = ""             # tên nhân vật (nếu có) — làm ngữ cảnh khi dịch
    kind: str = "dialogue"        # dialogue | choice | name | ui | db
    loc: list = field(default_factory=list)  # vị trí trong file, do extractor định nghĩa

    context: str = ""

    def key(self):
        return self.file, self.kind, self.speaker, self.text, self.context


@dataclass
class Project:
    engine: str
    root: str
    source_lang: str = "ja"
    target_lang: str = "vi"
    entries: list[Entry] = field(default_factory=list)
    # None = dự án cũ chưa có cấu hình riêng; được chụp lại khi dịch/trích xuất.
    translation_settings: dict | None = None

    project_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    installation: str = ""
    history: list[dict] = field(default_factory=list)
    source_hashes: dict[str, str] = field(default_factory=dict)

    def remember(self, path: Path):
        self.source_hashes[path.relative_to(self.root).as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()

    def matches(self, root: Path, engine: str, src: str, tgt: str) -> bool:
        return (self.engine == engine and Path(self.root).resolve() == root.resolve()
                and (self.source_lang, self.target_lang) == (src, tgt)
                and (not self.installation or self.installation == game_key(root, engine)))

    def signature(self, e: Entry) -> str:
        return digest([self.project_id, self.installation, self.engine, self.source_lang,
                       self.target_lang, e.key(), e.loc, e.id])

    def inherit(self, old: "Project") -> None:
        if not old.matches(Path(self.root), self.engine, self.source_lang, self.target_lang):
            raise ValueError("Khác game hoặc cặp ngôn ngữ. Hãy chọn tệp dự án khác.")
        self.project_id = old.project_id
        self.translation_settings = old.translation_settings
        self.history = old.history.copy()
        if self.engine == "unity":
            seen = {e.text for e in self.entries}
            self.entries.extend(e for e in old.entries if e.file == "(khi chơi)" and e.text not in seen)

        def groups(entries):
            result = defaultdict(list)
            for e in entries:
                result[e.file].append(e)
            return result

        current = groups(self.entries)
        for file, before in groups(old.entries).items():
            after = current[file]
            prev = [e.key() for e in before]
            now = [e.key() for e in after]
            counts, fresh = Counter(prev), Counter(now)
            unique = {key: i for i, key in enumerate(now) if counts[key] == 1}
            for key, count in fresh.items():
                if count > 1:
                    unique.pop(key, None)
            unchanged = prev == now
            for i, e in enumerate(before):
                if not e.translation:
                    continue
                j = unique.get(prev[i])
                if j is not None:
                    target = after[j]
                    # For script positions require an unchanged sequence or an actual neighbour.
                    anchored = any(0 <= i+k < len(prev) and 0 <= j+k < len(now)
                                   and prev[i+k] == now[j+k] and counts[prev[i+k]] == fresh[now[j+k]] == 1
                                   for k in (-1, 1))
                    if self.engine in ("tyrano", "renpy"):
                        safe = unchanged or anchored
                    else:
                        safe = e.id == target.id and e.loc == target.loc
                    if safe:
                        target.translation = e.translation
                        continue
                self.history.append(asdict(e))

    def save(self, path: str | Path) -> None:
        data = asdict(self)
        path = Path(path)
        # Ghi tạm cùng thư mục rồi thay thế nguyên tử.
        tmp = None
        try:
            with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                             prefix=".kenrorigt-", suffix=".tmp", delete=False) as f:
                tmp = Path(f.name)
                json.dump(data, f, ensure_ascii=False, indent=1)
            os.replace(tmp, path)
        finally:
            if tmp is not None:
                tmp.unlink(missing_ok=True)

    @classmethod
    def load(cls, path: str | Path) -> "Project":
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        if "project_id" not in data:
            data["project_id"] = str(uuid.uuid5(uuid.NAMESPACE_URL, Path(path).resolve().as_uri()))
        uuid.UUID(str(data["project_id"]))
        entries = [Entry(**e) for e in data.pop("entries")]
        return cls(**data, entries=entries)

    def progress(self) -> tuple[int, int]:
        return sum(1 for e in self.entries if e.translation), len(self.entries)

    # ---- CSV để dịch tay / gửi người khác hiệu đính ----
    def export_csv(self, path: str | Path) -> None:
        with open(path, "w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f)
            w.writerow(["id", "speaker", "kind", "text", "translation", "project_id",
                        "source_lang", "target_lang", "signature"])
            for e in self.entries:
                w.writerow([e.id, e.speaker, e.kind, e.text, e.translation, self.project_id,
                            self.source_lang, self.target_lang, self.signature(e)])

    def import_csv(self, path: str | Path, *, confirm_legacy=False, conflicts=None) -> int:
        by_id = {e.id: e for e in self.entries}
        ids = Counter(e.id for e in self.entries)
        keys = Counter(e.key() for e in self.entries)
        with open(path, encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f)
            headers = reader.fieldnames or []
            if not {"id", "text", "kind", "speaker", "translation"} <= set(headers) or len(headers) != len(set(headers)):
                raise ValueError("CSV thiếu cột hoặc trùng tiêu đề.")
            rows = list(reader)
        legacy = not {"project_id", "source_lang", "target_lang", "signature"}.intersection(headers)
        occurrences = Counter(row["id"] for row in rows)
        n = 0
        for line, row in enumerate(rows, 2):
            e = by_id.get(row["id"])
            if not (e and ids[e.id] == occurrences[e.id] == 1 and row["translation"] is not None
                    and (row["text"], row["kind"], row["speaker"]) == (e.text, e.kind, e.speaker)
                    and ((legacy and confirm_legacy and keys[e.key()] == 1)
                         or (row.get("project_id") == self.project_id
                             and row.get("source_lang") == self.source_lang
                             and row.get("target_lang") == self.target_lang
                             and row.get("signature") == self.signature(e)))):
                if conflicts is not None:
                    conflicts.append(line)
            elif e.translation != row["translation"]:
                e.translation = row["translation"]
                n += 1
        return n
