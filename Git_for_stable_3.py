#!/usr/bin/env python3
# coding: utf-8
"""
==============================================================================
Project:         findmydevice364-hub_lab
Owner:           #Phoenix89S_Lab©
Public Name:     Phoenix Hub "Baryshnikov"

Version:         3.8.0-alpha.2
VersionCode:     31.8.0.2
Build ID:        P3100-A2-20261201
Release channel: ALPHA
Revision:        32-BASE-A1-REBUILD-HLS-DREG-PARTS

File:            git_bot_for_stable.py

30-source IPTV collector, validation pipeline, RTRS normalizer,
Chebur catch-up preservation, Disney HLS handling and DREG split logging.

DREG:
    DREG_SKALA_4_0
    DREG_TITAN_2_8
    DREG_COMMON

POLICY:
- Ordinary donors are not globally deduplicated.
- HVK is a special unique-URL fallback donor.
- Only explicit 18+ blacklist filtering is applied.
- Entry-level M3U directives are preserved.
- HLS media segments are not interpreted as TV channels.
- Inconclusive stream checks are retained.
- Existing playlist entries are revalidated on every rebuild.
- Output files are replaced atomically, never append-grown.
- MP3 Moscow and Sevastopol profiles are independent.
==============================================================================
"""

import os
import re
import sys
import json
import time
import uuid
import shutil
import tarfile
import platform
import tempfile
import threading
import subprocess
import urllib.request
import urllib.error

from urllib.parse import urlsplit, urlunsplit
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed


# =============================================================================
# BUILD METADATA
# =============================================================================

VERSION = "3.8.0-alpha.2"
VERSION_CODE = "31.8.0.2"
BUILD_ID = "P3100-A2-20261201"
RELEASE_CHANNEL = "ALPHA"
REVISION = "32-BASE-A1-REBUILD-HLS-DREG-PARTS"

PROJECT_NAME = 'Phoenix Hub "Baryshnikov"'
SCRIPT_NAME = "git_bot_for_stable.py"


# =============================================================================
# DONOR URLS — 30 SOURCES (29 NORMAL + HVK)
# =============================================================================

SOURCE_URL = (
    "https://raw.githubusercontent.com/"
    "Phoenix89S/IpTV_playlist_2026Ru/main/ngenix_found_1.m3u"
)
SECOND_SOURCE_URL = (
    "https://raw.githubusercontent.com/Free-TV/IPTV/"
    "refs/heads/master/playlists/playlist_russia.m3u8"
)
THIRD_SOURCE_URL = (
    "https://raw.githubusercontent.com/"
    "Phoenix89S/Mir-IpTV-Ru-/main/Super_RTRS_2026.m3u"
)
TEST_CHANNELS_URL = (
    "https://raw.githubusercontent.com/"
    "Phoenix89S/IpTV_playlist_2026Ru/gh-pages/test_channels.m3u"
)
FIFTH_SOURCE_URL = "https://iptv.org.ua/iptv/avto-full.m3u"
SIXTH_SOURCE_URL = "https://smart-iptv.ru/russia.m3u"
SEVENTH_SOURCE_URL = (
    "https://raw.githubusercontent.com/"
    "Dmitryi55/ruIPTV/main/IPTVru.m3u"
)
EIGHTH_SOURCE_URL = (
    "https://raw.githubusercontent.com/"
    "findmydevice364-hub/zala/main/zala_N.m3u"
)
NINTH_SOURCE_URL = (
    "https://raw.githubusercontent.com/"
    "findmydevice364-hub/zala/main/find_output/04_final/"
    "AGGREGATED_MASTER.m3u"
)

CHEBUR_SOURCE_URL = (
    "https://raw.githubusercontent.com/"
    "spartvan/iptvrus/dh-pages/Чебур.NET_2.m3u"
)
ELEVENTH_SOURCE_URL = (
    "https://raw.githubusercontent.com/"
    "vvv1negret/iptvru/main/IPTVru.m3u"
)
TWELFTH_SOURCE_URL = (
    "https://raw.githubusercontent.com/"
    "artem-art998/IPTVru/main/iptv126.m3u"
)
DISNEY_SOURCE_URL = (
    "https://raw.githubusercontent.com/"
    "kanaldisneyplus/Disney_iptvRU/main/hls/playlist.m3u8"
)
HVK_CONTROL_SOURCE_URL = (
    "https://raw.githubusercontent.com/"
    "findmydevice364-hub/zala/main/hvk.m3u"
)
CHANNELS_INVENTORY_SOURCE_URL = (
    "https://raw.githubusercontent.com/"
    "findmydevice364-hub/zala/main/find_output/03_channels/"
    "channels_inventory.m3u"
)
ALISKA_SOURCE_URL = (
    "https://raw.githubusercontent.com/"
    "findmydevice364-hub/zala/main/Aliska.m3u"
)
VASIL_SOURCE_URL = (
    "https://raw.githubusercontent.com/"
    "vasil133767-afk/my-iptv/main/playlist.m3u"
)

OSOBO_B_SOURCE_URL = (
    "https://raw.githubusercontent.com/"
    "findmydevice364-hub/zala/main/osobo/B.m3u"
)
OSOBO_DDD_SOURCE_URL = (
    "https://raw.githubusercontent.com/"
    "findmydevice364-hub/zala/main/osobo/DDD.m3u"
)
OSOBO_HH1_SOURCE_URL = (
    "https://raw.githubusercontent.com/"
    "findmydevice364-hub/zala/main/osobo/HH (1).m3u"
)
OSOBO_HH_SOURCE_URL = (
    "https://raw.githubusercontent.com/"
    "findmydevice364-hub/zala/main/osobo/HH.m3u"
)
OSOBO_PL1_SOURCE_URL = (
    "https://raw.githubusercontent.com/"
    "findmydevice364-hub/zala/main/osobo/PL1.m3u"
)
OSOBO_RAPID_SOURCE_URL = (
    "https://raw.githubusercontent.com/"
    "findmydevice364-hub/zala/main/osobo/RAPID.m3u"
)
OSOBO_RO_SOURCE_URL = (
    "https://raw.githubusercontent.com/"
    "findmydevice364-hub/zala/main/osobo/RO.m3u"
)
OSOBO_T_SOURCE_URL = (
    "https://raw.githubusercontent.com/"
    "findmydevice364-hub/zala/main/osobo/T.m3u"
)
OSOBO_CHANNELS_SOURCE_URL = (
    "https://raw.githubusercontent.com/"
    "findmydevice364-hub/zala/main/osobo/channels.m3u"
)
OSOBO_LIST_SOURCE_URL = (
    "https://raw.githubusercontent.com/"
    "findmydevice364-hub/zala/main/osobo/list.m3u"
)
OSOBO_PLAYLIST2_SOURCE_URL = (
    "https://raw.githubusercontent.com/"
    "findmydevice364-hub/zala/main/osobo/playlist(2).m3u"
)
OSOBO_PLAYLIST_SOURCE_URL = (
    "https://raw.githubusercontent.com/"
    "findmydevice364-hub/zala/main/osobo/playlist.m3u"
)
OSOBO_WET_SOURCE_URL = (
    "https://raw.githubusercontent.com/"
    "findmydevice364-hub/zala/main/osobo/weT.m3u"
)


# Environment overrides for every donor.
for _source_name in (
    "SOURCE_URL",
    "SECOND_SOURCE_URL",
    "THIRD_SOURCE_URL",
    "TEST_CHANNELS_URL",
    "FIFTH_SOURCE_URL",
    "SIXTH_SOURCE_URL",
    "SEVENTH_SOURCE_URL",
    "EIGHTH_SOURCE_URL",
    "NINTH_SOURCE_URL",
    "CHEBUR_SOURCE_URL",
    "ELEVENTH_SOURCE_URL",
    "TWELFTH_SOURCE_URL",
    "DISNEY_SOURCE_URL",
    "HVK_CONTROL_SOURCE_URL",
    "CHANNELS_INVENTORY_SOURCE_URL",
    "ALISKA_SOURCE_URL",
    "VASIL_SOURCE_URL",
    "OSOBO_B_SOURCE_URL",
    "OSOBO_DDD_SOURCE_URL",
    "OSOBO_HH1_SOURCE_URL",
    "OSOBO_HH_SOURCE_URL",
    "OSOBO_PL1_SOURCE_URL",
    "OSOBO_RAPID_SOURCE_URL",
    "OSOBO_RO_SOURCE_URL",
    "OSOBO_T_SOURCE_URL",
    "OSOBO_CHANNELS_SOURCE_URL",
    "OSOBO_LIST_SOURCE_URL",
    "OSOBO_PLAYLIST2_SOURCE_URL",
    "OSOBO_PLAYLIST_SOURCE_URL",
    "OSOBO_WET_SOURCE_URL",
):
    globals()[_source_name] = os.environ.get(
        _source_name, globals()[_source_name]
    )


# =============================================================================
# RUNTIME CONFIGURATION
# =============================================================================

def env_bool(name, default):
    return os.environ.get(
        name, str(default)
    ).strip().lower() in ("1", "true", "yes", "on")


SKIP_PUSH = env_bool("SKIP_PUSH", True)

TARGET_PUSH_BRANCH = os.environ.get(
    "TARGET_PUSH_BRANCH", "gh-pages-2"
).strip()

DREG_INCLUDE_IN_GIT = env_bool("DREG_INCLUDE_IN_GIT", True)

MAX_SOURCE_WORKERS = max(1, int(os.environ.get("MAX_SOURCE_WORKERS", "15")))
MAX_STREAM_WORKERS = max(1, int(os.environ.get("MAX_STREAM_WORKERS", "12")))
MAX_RTRS_WORKERS = max(1, int(os.environ.get("MAX_RTRS_WORKERS", "8")))

FETCH_TIMEOUT = max(1, int(os.environ.get("FETCH_TIMEOUT", "45")))
FETCH_ATTEMPTS = max(1, int(os.environ.get("FETCH_ATTEMPTS", "5")))
STREAM_TIMEOUT = max(1, int(os.environ.get("STREAM_TIMEOUT", "12")))
FFPROBE_TIMEOUT = max(1, int(os.environ.get("FFPROBE_TIMEOUT", "20")))

DREG_PART_MAX_BYTES = max(
    64 * 1024,
    int(os.environ.get("DREG_PART_MAX_BYTES", str(8 * 1024 * 1024))),
)
DREG_MAX_PARTS = 4


# =============================================================================
# OUTPUT FILES
# =============================================================================

TARGET_MIR = "IPTVmir.m3u8"
TARGET_STABLE_LEGACY = "legacy/IPTVstable.m3u8"
TARGET_STABLE = "stable.m3u"
TARGET_RTRS_STABLE = "RTRS_stable.m3u8"

LOG_DIR = "logs"

LOG_NAMES = {
    "COMMON": "DREG_COMMON",
    "SKALA": "DREG_SKALA_4_0",
    "TITAN": "DREG_TITAN_2_8",
}


# =============================================================================
# INDEPENDENT MP3 PROFILES
# =============================================================================

# These profiles intentionally start without guessed sources or channel maps.
# Configure their independent source URLs using environment variables.
# They are never merged into the four ordinary IPTV targets.

def parse_env_url_list(name):
    value = os.environ.get(name, "").strip()
    if not value:
        return []
    return [item.strip() for item in value.split(";") if item.strip()]


MP3_PROFILES = {
    "MOSCOW": {
        "title": "MP3 Moscow",
        "target": os.environ.get(
            "MP3_MOSCOW_OUTPUT", "MP3_Moscow.m3u8"
        ),
        "sources": parse_env_url_list("MP3_MOSCOW_SOURCE_URLS"),
        "group": "Радио Москва",
        "channel_map": {},
        "category_order": ["Новости", "Музыка", "Прочее"],
    },
    "SEVASTOPOL": {
        "title": "MP3 Sevastopol",
        "target": os.environ.get(
            "MP3_SEVASTOPOL_OUTPUT", "MP3_Sevastopol.m3u8"
        ),
        "sources": parse_env_url_list("MP3_SEVASTOPOL_SOURCE_URLS"),
        "group": "Радио Севастополь",
        "channel_map": {},
        "category_order": ["Новости", "Музыка", "Прочее"],
    },
}


# =============================================================================
# 18+ BLACKLIST — NO OTHER CONTENT FILTERS
# =============================================================================

BLACKLIST = {
    "playboy",
    "erox",
    "blue hustler",
    "barely legal",
    "adult",
    "private",
    "penthouse",
    "senstv",
    "o-la-la",
    "xxx",
    "18+",
    "porn",
    "hustler",
}


# =============================================================================
# RTRS CHANNEL MAP — SD/HD + ALIASES
# =============================================================================

_RTRS_NAMES = [
    "Первый канал",
    "Россия 1",
    "Матч ТВ",
    "НТВ",
    "Пятый канал",
    "Россия К",
    "Россия 24",
    "Карусель",
    "ОТР",
    "ТВ Центр",
    "РЕН ТВ",
    "Спас",
    "СТС",
    "Домашний",
    "ТВ-3",
    "Пятница!",
    "Звезда",
    "Мир",
    "ТНТ",
    "Муз-ТВ",
]

RTRS_CHANNELS_MAP = {}

for _index, _channel_name in enumerate(_RTRS_NAMES, 1):
    _key = _channel_name.casefold().replace("ё", "е")
    RTRS_CHANNELS_MAP[_key] = (
        "РТРС SD",
        f"{_index}.SD {_channel_name}",
        _index,
    )
    RTRS_CHANNELS_MAP[_key + " hd"] = (
        "РТРС HD",
        f"{_index}.HD {_channel_name} HD",
        100 + _index,
    )

RTRS_CHANNELS_MAP.update({
    "твц": ("РТРС SD", "10.SD ТВ Центр", 10),
    "твц hd": ("РТРС HD", "10.HD ТВ Центр HD", 110),
    "тв3": ("РТРС SD", "15.SD ТВ-3", 15),
    "тв 3": ("РТРС SD", "15.SD ТВ-3", 15),
    "тв3 hd": ("РТРС HD", "15.HD ТВ-3 HD", 115),
    "тв 3 hd": ("РТРС HD", "15.HD ТВ-3 HD", 115),
})


# =============================================================================
# THEMATIC CLASSIFICATION
# =============================================================================

CATEGORY_RULES = [
    ("Новости", [
        "новост", "news", "россия 24", "рбк", "rbc",
        "известия", "жизнь", "москва 24", "миротворец",
        "rt", "russia today", "bbc", "cnn", "euronews",
        "tv rain", "дождь", "current time", "наст. время",
        "360", "life", "life news",
    ]),
    ("Музыка", [
        "муз", "music", "радио", "radio", "hit", "mtv",
        "vh1", "jazz", "rock", "dance", "hip-hop",
        "hiphop", "shanson", "шансон", "europa plus",
        "love radio", "bridge", "bridge tv", "ru.tv",
        "music box",
    ]),
    ("Детские", [
        "дет", "kids", "cartoon", "мульт", "карусель",
        "disney", "nickelodeon", "baby", "детский",
        "мультик", "cartoon network", "nick jr",
        "мультиландия",
    ]),
    ("Кино", [
        "кино", "movie", "film", "cinema", "фильм",
        "кинохит", "кинопремьера", "premiere",
        "киносемья", "kino", "fox", "hbo", "amc",
        "sony", "кинопоказ", "кинокомедия",
        "индийское кино", "наше кино",
    ]),
    ("Еда", [
        "еда", "food", "кулинар", "кухня", "кухон",
        "рецепт", "рецепты", "cooking", "cook",
        "chef", "gastro", "гастроном", "food network",
        "food tv", "вкусно", "готовим", "готовка",
        "телекафе", "кухня тв", "кулинария",
    ]),
    ("Познавательные", [
        "познават", "discovery", "national geographic",
        "nat geo", "history", "animal", "наука", "doc",
        "докум", "viasat", "viasat history",
        "viasat nature", "animal planet",
        "discovery science",
    ]),
    ("Развлекательные", [
        "развлек", "comedy", "юмор", "тв3", "пятница",
        "тнт", "ctc", "стс", "юморист", "квн",
        "comedy club", "тнт4", "2x2",
    ]),
    ("Научные", [
        "науч", "science", "cosmos", "space", "tech",
        "техно", "наука 2.0", "science 2.0",
        "galaxy", "cosmos tv",
    ]),
]

CATEGORY_ORDER = [
    "Новости",
    "Музыка",
    "Детские",
    "Кино",
    "Еда",
    "Познавательные",
    "Развлекательные",
    "Научные",
    "Прочее",
]


# =============================================================================
# DREG — SPLIT JOURNALS, SHARED CHRONOLOGY
# =============================================================================

class SplitJournal:
    """
    Rotating UTF-8 JSONL journal.

    Files:
        DREG_COMMON_part_1.txt ... DREG_COMMON_part_4.txt
        DREG_SKALA_4_0_part_1.txt ... _part_4.txt
        DREG_TITAN_2_8_part_1.txt ... _part_4.txt

    The first three parts respect DREG_PART_MAX_BYTES. The fourth part is
    an overflow part and is allowed to exceed the configured size so that
    events are never silently discarded.
    """

    def __init__(self, stem):
        self.stem = stem
        self.part = 1
        self.handle = None
        self.paths = []
        self.overflow_warned = False
        os.makedirs(LOG_DIR, exist_ok=True)
        self._open_part(1, truncate=True)

    def _path(self, part):
        return os.path.join(
            LOG_DIR,
            f"{self.stem}_part_{part}.txt",
        )

    def _open_part(self, part, truncate=False):
        if self.handle:
            try:
                self.handle.flush()
                self.handle.close()
            except Exception:
                pass

        self.part = part
        path = self._path(part)
        mode = "w" if truncate else "a"
        self.handle = open(
            path,
            mode,
            encoding="utf-8",
            buffering=1,
        )

        if path not in self.paths:
            self.paths.append(path)

    def write(self, line):
        encoded_size = len((line + "\n").encode("utf-8"))

        try:
            current_size = os.path.getsize(self._path(self.part))
        except OSError:
            current_size = 0

        if (
            self.part < DREG_MAX_PARTS
            and current_size > 0
            and current_size + encoded_size > DREG_PART_MAX_BYTES
        ):
            self._open_part(self.part + 1, truncate=True)

        elif (
            self.part == DREG_MAX_PARTS
            and not self.overflow_warned
            and current_size + encoded_size > DREG_PART_MAX_BYTES
        ):
            self.overflow_warned = True
            try:
                sys.__stderr__.write(
                    f"[DREG] {self.stem}: достигнут лимит "
                    f"{DREG_MAX_PARTS} частей; часть 4 продолжит "
                    "принимать записи, чтобы не терять события.\n"
                )
                sys.__stderr__.flush()
            except Exception:
                pass

        self.handle.write(line + "\n")
        self.handle.flush()

    def close(self):
        if self.handle:
            try:
                self.handle.flush()
                self.handle.close()
            except Exception:
                pass
            self.handle = None


class DREGManager:
    """Thread-safe DREG with identical SKALA/TITAN records in COMMON."""

    def __init__(self):
        self.run_id = uuid.uuid4().hex[:12].upper()
        self.seq = 0
        self.lock = threading.RLock()
        self.enabled = True
        self.journals = {}

        try:
            for key, stem in LOG_NAMES.items():
                self.journals[key] = SplitJournal(stem)
        except Exception as exc:
            self.enabled = False
            self.close()
            try:
                sys.__stderr__.write(f"DREG initialization failed: {exc}\n")
            except Exception:
                pass

    def close(self):
        for journal in self.journals.values():
            try:
                journal.close()
            except Exception:
                pass

    def _write(self, key, serialized):
        journal = self.journals.get(key)
        if journal:
            try:
                journal.write(serialized)
            except Exception:
                pass

    def log(self, system, event, level="INFO", **fields):
        if not self.enabled:
            return

        with self.lock:
            self.seq += 1
            record = {
                "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S"),
                "run_id": self.run_id,
                "seq": self.seq,
                "system": system,
                "level": level,
                "event": event,
                "fields": fields,
            }

            serialized = json.dumps(
                record, ensure_ascii=False, default=str
            )

            if system == "DREG_SKALA_4_0":
                self._write("SKALA", serialized)
                self._write("COMMON", serialized)
            elif system == "DREG_TITAN_2_8":
                self._write("TITAN", serialized)
                self._write("COMMON", serialized)
            else:
                self._write("COMMON", serialized)

    def console(self, stream_name, value):
        if value:
            self.log(
                "DREG_COMMON",
                "CONSOLE",
                stream=stream_name,
                text=value.rstrip("\n"),
            )

    def flush(self):
        with self.lock:
            for journal in self.journals.values():
                try:
                    if journal.handle:
                        journal.handle.flush()
                except Exception:
                    pass


class DREGConsoleTee:
    """Mirror stdout/stderr to the original console and DREG_COMMON."""

    def __init__(self, original, manager, stream_name):
        self.original = original
        self.manager = manager
        self.stream_name = stream_name
        self.buffer = ""

    def write(self, value):
        result = self.original.write(value)

        try:
            self.buffer += value
            while "\n" in self.buffer:
                line, self.buffer = self.buffer.split("\n", 1)
                self.manager.console(self.stream_name, line)
        except Exception:
            pass

        return result

    def flush(self):
        try:
            self.original.flush()
        except Exception:
            pass

        if self.buffer:
            try:
                self.manager.console(self.stream_name, self.buffer)
            except Exception:
                pass
            self.buffer = ""

    def isatty(self):
        return (
            self.original.isatty()
            if hasattr(self.original, "isatty")
            else False
        )

    def fileno(self):
        return self.original.fileno()

    @property
    def encoding(self):
        return getattr(self.original, "encoding", "utf-8")

    def writable(self):
        return True


DREG = None
_ORIGINAL_STDOUT = sys.stdout
_ORIGINAL_STDERR = sys.stderr


def start_dreg():
    global DREG

    if DREG is not None:
        return

    DREG = DREGManager()

    if DREG.enabled:
        sys.stdout = DREGConsoleTee(
            _ORIGINAL_STDOUT, DREG, "stdout"
        )
        sys.stderr = DREGConsoleTee(
            _ORIGINAL_STDERR, DREG, "stderr"
        )

    DREG.log(
        "DREG_COMMON",
        "RUN_START",
        version=VERSION,
        version_code=VERSION_CODE,
        build_id=BUILD_ID,
        release_channel=RELEASE_CHANNEL,
        revision=REVISION,
        run_id=DREG.run_id,
        skip_push=SKIP_PUSH,
        target_branch=TARGET_PUSH_BRANCH,
        python=platform.python_version(),
        platform=platform.platform(),
        source_count=30,
        dreg_part_max_bytes=DREG_PART_MAX_BYTES,
        dreg_max_parts=DREG_MAX_PARTS,
    )

    DREG.log(
        "DREG_SKALA_4_0",
        "SKALA_INITIALIZED",
        description="Operational event chronology initialized",
    )

    DREG.log(
        "DREG_TITAN_2_8",
        "TITAN_INITIALIZED",
        description="Extended diagnostic journal initialized",
    )


def dlog(system, event, level="INFO", **fields):
    try:
        if DREG is not None:
            DREG.log(system, event, level, **fields)
    except Exception:
        pass


def stop_dreg_for_git():
    """Flush and close journals before Git stages their final snapshot."""
    global DREG

    if DREG is None:
        return

    try:
        sys.stdout.flush()
        sys.stderr.flush()
    except Exception:
        pass

    sys.stdout = _ORIGINAL_STDOUT
    sys.stderr = _ORIGINAL_STDERR

    try:
        DREG.flush()
        DREG.close()
    except Exception:
        pass


def get_dreg_files():
    files = []
    if not os.path.isdir(LOG_DIR):
        return files

    for filename in sorted(os.listdir(LOG_DIR)):
        if filename.startswith((
            "DREG_COMMON_part_",
            "DREG_SKALA_4_0_part_",
            "DREG_TITAN_2_8_part_",
        )) and filename.endswith(".txt"):
            path = os.path.join(LOG_DIR, filename)
            if os.path.isfile(path):
                files.append(path)

    return files


# =============================================================================
# SHARED STREAM CHECK CACHE
# =============================================================================

_STREAM_CHECK_CACHE = {}
_STREAM_CHECK_IN_PROGRESS = {}
_STREAM_CHECK_LOCK = threading.Lock()


# =============================================================================
# GIT UTILITIES
# =============================================================================

def run(cmd, cwd=None, check=True):
    try:
        return subprocess.run(
            cmd,
            cwd=cwd,
            check=check,
            capture_output=True,
            text=True,
        )
    except subprocess.CalledProcessError as exc:
        print(f"Команда {' '.join(cmd)} завершилась с ошибкой: {exc}")
        print(f"stderr:\n{exc.stderr}")

        dlog(
            "DREG_SKALA_4_0",
            "COMMAND_FAILED",
            "ERROR",
            command=cmd,
            stderr=exc.stderr,
            returncode=exc.returncode,
        )
        raise


def git_is_clean():
    result = run(
        ["git", "status", "--porcelain", "--untracked-files=all"],
        check=True,
    )

    remaining = []

    for line in result.stdout.splitlines():
        path = line[3:].replace("\\", "/") if len(line) >= 4 else ""

        if path.startswith("logs/"):
            continue

        remaining.append(line)

    return not remaining


def ensure_on_branch(branch=TARGET_PUSH_BRANCH):
    if not branch or branch.startswith("-"):
        raise ValueError(f"Некорректное имя ветки: {branch!r}")

    run(["git", "fetch", "origin", branch])

    local_exists = subprocess.run(
        ["git", "show-ref", "--verify", f"refs/heads/{branch}"],
        capture_output=True,
        text=True,
    ).returncode == 0

    if local_exists:
        run(["git", "checkout", branch])
    else:
        run(["git", "checkout", "-b", branch, f"origin/{branch}"])

    run(["git", "pull", "--ff-only", "origin", branch])

# =============================================================================
# NETWORK FETCH
# =============================================================================

def _decode_response(raw_data):
    for encoding in ("utf-8-sig", "utf-8", "cp1251", "latin-1"):
        try:
            return raw_data.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw_data.decode("utf-8", errors="replace")


def fetch_url(url, timeout=FETCH_TIMEOUT, attempts=FETCH_ATTEMPTS):
    if not url:
        return ""

    last_error = None

    headers = {
        "User-Agent": "Mozilla/5.0 (compatible; PhoenixBaryshnikov/3.8)",
        "Accept": "*/*",
        "Cache-Control": "no-cache",
    }

    for attempt in range(1, attempts + 1):
        started = time.monotonic()

        dlog(
            "DREG_TITAN_2_8",
            "FETCH_ATTEMPT",
            url=url,
            attempt=attempt,
            max_attempts=attempts,
        )

        try:
            request = urllib.request.Request(url, headers=headers)

            with urllib.request.urlopen(
                request, timeout=timeout
            ) as response:
                raw_data = response.read()
                content_length = response.headers.get("Content-Length")
                status = getattr(response, "status", None)

            if not raw_data:
                raise ValueError("Источник вернул пустое тело")

            if content_length:
                expected = int(content_length)
                if len(raw_data) != expected:
                    raise ValueError(
                        f"Неполная загрузка: {len(raw_data)}/{expected}"
                    )

            decoded = _decode_response(raw_data)

            dlog(
                "DREG_SKALA_4_0",
                "DONOR_FETCH_SUCCESS",
                url=url,
                bytes=len(raw_data),
                status=status,
                elapsed=round(time.monotonic() - started, 3),
            )

            return decoded

        except Exception as exc:
            last_error = str(exc)

            dlog(
                "DREG_TITAN_2_8",
                "FETCH_RETRY",
                "WARNING",
                url=url,
                attempt=attempt,
                error=last_error,
            )

            print(
                f"Ошибка загрузки (попытка {attempt}/{attempts}): "
                f"{url}: {exc}"
            )

            if attempt < attempts:
                time.sleep(min(3 * attempt, 15))

    dlog(
        "DREG_SKALA_4_0",
        "DONOR_FETCH_FAILED",
        "ERROR",
        url=url,
        attempts=attempts,
        error=last_error,
    )

    print(f"Донор не загружен после {attempts} попыток: {url}")
    return ""


# =============================================================================
# HTTP VALIDATION — HEAD -> GET
# =============================================================================

def check_stream_alive_simple(url, timeout=STREAM_TIMEOUT):
    """
    Returns:
        True  — HTTP endpoint returned readable media data.
        False — both HTTP probes definitively returned 404/410.
        None  — inconclusive; do not reject the candidate.
    """

    if not url or not url.lower().startswith(("http://", "https://")):
        return None

    headers = {
        "User-Agent": "VLC/3.0.16 LibVLC/3.0.16",
        "Accept": "*/*",
    }

    definitive_statuses = []
    successful_http = False

    # HEAD probe.
    try:
        request = urllib.request.Request(
            url,
            headers=headers,
            method="HEAD",
        )

        with urllib.request.urlopen(request, timeout=timeout) as response:
            status = getattr(response, "status", 200)

            if 200 <= status < 400:
                successful_http = True

            dlog(
                "DREG_TITAN_2_8",
                "HTTP_HEAD_RESULT",
                url=url,
                status=status,
            )

    except urllib.error.HTTPError as exc:
        if exc.code in (404, 410):
            definitive_statuses.append(exc.code)

        dlog(
            "DREG_TITAN_2_8",
            "HTTP_HEAD_ERROR",
            "WARNING",
            url=url,
            status=exc.code,
        )

    except Exception as exc:
        dlog(
            "DREG_TITAN_2_8",
            "HTTP_HEAD_INCONCLUSIVE",
            "WARNING",
            url=url,
            error=str(exc),
        )

    # GET range probe. HEAD failure alone is not enough to reject a stream.
    try:
        get_headers = dict(headers)
        get_headers["Range"] = "bytes=0-2047"

        request = urllib.request.Request(
            url,
            headers=get_headers,
            method="GET",
        )

        with urllib.request.urlopen(request, timeout=timeout) as response:
            chunk = response.read(2048)
            status = getattr(response, "status", 200)

            if 200 <= status < 400 and chunk:
                successful_http = True

                dlog(
                    "DREG_TITAN_2_8",
                    "HTTP_GET_OK",
                    url=url,
                    status=status,
                    bytes_read=len(chunk),
                )

    except urllib.error.HTTPError as exc:
        if exc.code in (404, 410):
            definitive_statuses.append(exc.code)

        dlog(
            "DREG_TITAN_2_8",
            "HTTP_GET_ERROR",
            "WARNING",
            url=url,
            status=exc.code,
        )

    except Exception as exc:
        dlog(
            "DREG_TITAN_2_8",
            "HTTP_GET_INCONCLUSIVE",
            "WARNING",
            url=url,
            error=str(exc),
        )

    if successful_http:
        return True

    if (
        len(definitive_statuses) >= 2
        and all(code in (404, 410) for code in definitive_statuses)
    ):
        return False

    return None


# =============================================================================
# FFPROBE BOOTSTRAP
# =============================================================================

def ensure_ffprobe():
    existing = shutil.which("ffprobe")

    if existing:
        dlog(
            "DREG_SKALA_4_0",
            "FFPROBE_FOUND",
            path=existing,
            bootstrap=False,
        )
        print(f"Найден системный ffprobe: {existing}")
        return True

    system = platform.system().lower()
    machine = platform.machine().lower()

    if system != "linux" or machine not in ("x86_64", "amd64"):
        print(
            "Автозагрузка ffprobe поддерживается только Linux x86_64. "
            f"Текущая платформа: {system}/{machine}"
        )

        dlog(
            "DREG_SKALA_4_0",
            "FFPROBE_UNAVAILABLE",
            "ERROR",
            platform=f"{system}/{machine}",
        )
        return False

    cache_dir = os.path.join(
        os.path.expanduser("~"),
        ".cache",
        "iptv_bot_bin",
    )
    os.makedirs(cache_dir, exist_ok=True)

    target = os.path.join(cache_dir, "ffprobe")

    def activate(path):
        try:
            os.chmod(path, 0o755)

            result = subprocess.run(
                [path, "-version"],
                capture_output=True,
                text=True,
                timeout=8,
            )

            if result.returncode:
                return False

            os.environ["PATH"] = (
                cache_dir + os.pathsep + os.environ.get("PATH", "")
            )
            return True

        except Exception:
            return False

    if os.path.isfile(target) and activate(target):
        dlog(
            "DREG_SKALA_4_0",
            "FFPROBE_CACHE_READY",
            path=target,
        )
        return True

    try:
        if os.path.exists(target):
            os.remove(target)
    except OSError:
        pass

    download_url = (
        "https://johnvansickle.com/ffmpeg/releases/"
        "ffmpeg-release-amd64-static.tar.xz"
    )

    archive_path = None
    binary_path = None

    try:
        fd, archive_path = tempfile.mkstemp(
            prefix="phoenix-ffmpeg-",
            suffix=".tar.xz",
        )
        os.close(fd)

        request = urllib.request.Request(
            download_url,
            headers={"User-Agent": "PhoenixBaryshnikovBootstrap/3.8"},
        )

        with urllib.request.urlopen(request, timeout=60) as response:
            with open(archive_path, "wb") as output:
                shutil.copyfileobj(response, output)

        with tarfile.open(archive_path, mode="r:xz") as archive:
            member = next(
                (
                    item for item in archive.getmembers()
                    if item.isfile()
                    and item.name.rstrip("/").endswith("/ffprobe")
                ),
                None,
            )

            if member is None:
                raise RuntimeError("В архиве не найден ffprobe")

            source = archive.extractfile(member)

            if source is None:
                raise RuntimeError("Не удалось прочитать ffprobe")

            fd, binary_path = tempfile.mkstemp(
                prefix="ffprobe-",
                dir=cache_dir,
            )

            with os.fdopen(fd, "wb") as output, source:
                shutil.copyfileobj(source, output)

        os.chmod(binary_path, 0o755)

        check = subprocess.run(
            [binary_path, "-version"],
            capture_output=True,
            text=True,
            timeout=10,
        )

        if check.returncode:
            raise RuntimeError("Скачанный ffprobe не запускается")

        os.replace(binary_path, target)
        binary_path = None

        os.environ["PATH"] = (
            cache_dir + os.pathsep + os.environ.get("PATH", "")
        )

        dlog(
            "DREG_SKALA_4_0",
            "FFPROBE_BOOTSTRAP_SUCCESS",
            path=target,
        )
        return True

    except Exception as exc:
        dlog(
            "DREG_SKALA_4_0",
            "FFPROBE_BOOTSTRAP_FAILED",
            "ERROR",
            error=str(exc),
        )
        print(f"Не удалось подготовить ffprobe: {exc}")
        return False

    finally:
        for path in (archive_path, binary_path):
            if path:
                try:
                    os.remove(path)
                except OSError:
                    pass


# =============================================================================
# FFPROBE VALIDATION — TRI-STATE
# =============================================================================

def check_stream_quality_ffprobe(url, timeout=FFPROBE_TIMEOUT):
    """
    Returns:
        True  — audio/video stream found.
        False — successful probe, no audio/video streams.
        None  — probe failed, timed out or inconclusive.
    """

    if not url or not url.lower().startswith(("http://", "https://")):
        return None

    if not shutil.which("ffprobe"):
        return None

    command = [
        "ffprobe",
        "-v", "error",
        "-print_format", "json",
        "-show_streams",
        "-show_format",
        "-rw_timeout", str(int(timeout * 1_000_000)),
        url,
    ]

    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=timeout + 2,
        )

        if result.returncode:
            dlog(
                "DREG_TITAN_2_8",
                "FFPROBE_INCONCLUSIVE",
                "WARNING",
                url=url,
                returncode=result.returncode,
                stderr=(result.stderr or "")[:500],
            )
            return None

        data = json.loads(result.stdout or "{}")
        streams = data.get("streams", [])

        valid = any(
            stream.get("codec_type") in ("audio", "video")
            for stream in streams
        )

        dlog(
            "DREG_TITAN_2_8",
            "FFPROBE_RESULT",
            url=url,
            valid=valid,
            stream_count=len(streams),
        )

        return valid

    except subprocess.TimeoutExpired:
        dlog(
            "DREG_TITAN_2_8",
            "FFPROBE_TIMEOUT",
            "WARNING",
            url=url,
            timeout=timeout,
        )
        return None

    except Exception as exc:
        dlog(
            "DREG_TITAN_2_8",
            "FFPROBE_ERROR",
            "WARNING",
            url=url,
            error=str(exc),
        )
        return None


# =============================================================================
# STREAM VALIDATION — ONE CHECK PER URL PER RUN
# =============================================================================

def check_stream_all(url):
    """
    Conservative policy:
    - Positive HTTP or ffprobe result: retain.
    - Inconclusive result: retain.
    - Reject only when HTTP definitively reports 404/410 and ffprobe
      successfully confirms absence of audio/video streams.
    """

    if not url or not url.lower().startswith(("http://", "https://")):
        return False

    with _STREAM_CHECK_LOCK:
        if url in _STREAM_CHECK_CACHE:
            result = _STREAM_CHECK_CACHE[url]

            dlog(
                "DREG_TITAN_2_8",
                "STREAM_CACHE_HIT",
                url=url,
                result=result,
            )
            return result

        event = _STREAM_CHECK_IN_PROGRESS.get(url)

        if event is None:
            event = threading.Event()
            _STREAM_CHECK_IN_PROGRESS[url] = event
            owner = True

            dlog(
                "DREG_TITAN_2_8",
                "STREAM_CACHE_MISS",
                url=url,
            )
        else:
            owner = False

            dlog(
                "DREG_TITAN_2_8",
                "STREAM_WAIT_FOR_CHECK",
                url=url,
            )

    if not owner:
        event.wait()

        with _STREAM_CHECK_LOCK:
            result = _STREAM_CHECK_CACHE.get(url, True)

        dlog(
            "DREG_TITAN_2_8",
            "STREAM_WAIT_COMPLETE",
            url=url,
            result=result,
        )
        return result

    valid = True

    try:
        http_result = check_stream_alive_simple(url)

        if http_result is True:
            valid = True
            ffprobe_result = None
        else:
            ffprobe_result = check_stream_quality_ffprobe(url)

            if ffprobe_result is True:
                valid = True
            elif http_result is False and ffprobe_result is False:
                valid = False
            else:
                valid = True

        dlog(
            "DREG_SKALA_4_0",
            "STREAM_VALIDATION_COMPLETE",
            url=url,
            http_result=http_result,
            ffprobe_result=ffprobe_result,
            valid=valid,
        )

        return valid

    except Exception as exc:
        valid = True

        dlog(
            "DREG_TITAN_2_8",
            "STREAM_VALIDATION_EXCEPTION",
            "WARNING",
            url=url,
            error=str(exc),
            policy="inconclusive_preserved",
        )
        return valid

    finally:
        with _STREAM_CHECK_LOCK:
            _STREAM_CHECK_CACHE[url] = valid

            completed = _STREAM_CHECK_IN_PROGRESS.pop(url, None)
            if completed is not None:
                completed.set()


# =============================================================================
# M3U PARSER — ENTRY DIRECTIVES + HLS MASTER/MEDIA PROTECTION
# =============================================================================

PRESERVED_DIRECTIVE_PREFIXES = (
    "#EXTVLCOPT:",
    "#EXTGRP:",
    "#KODIPROP:",
    "#EXTHTTP:",
    "#EXT-X-DEFINE:",
    "#EXT-X-SESSION-DATA:",
    "#EXT-X-SESSION-KEY:",
)

HLS_NON_CHANNEL_DIRECTIVES = (
    "#EXT-X-VERSION:",
    "#EXT-X-TARGETDURATION:",
    "#EXT-X-MEDIA-SEQUENCE:",
    "#EXT-X-DISCONTINUITY-SEQUENCE:",
    "#EXT-X-PLAYLIST-TYPE:",
    "#EXT-X-ENDLIST",
    "#EXT-X-DISCONTINUITY",
    "#EXT-X-BYTERANGE:",
    "#EXT-X-MAP:",
    "#EXT-X-KEY:",
    "#EXT-X-PART:",
    "#EXT-X-PRELOAD-HINT:",
    "#EXT-X-SERVER-CONTROL:",
    "#EXT-X-SKIP:",
    "#EXT-X-PROGRAM-DATE-TIME:",
    "#EXT-X-DATERANGE:",
    "#EXT-X-GAP",
    "#EXT-X-BITRATE:",
    "#EXT-X-I-FRAMES-ONLY",
    "#EXT-X-START:",
    "#EXT-X-RENDITION-REPORT:",
    "#EXT-X-IMAGE-STREAM-INF:",
)


def _is_preserved_directive(line):
    upper = line.strip().upper()
    return upper.startswith(PRESERVED_DIRECTIVE_PREFIXES)


def _is_hls_non_channel_directive(line):
    upper = line.strip().upper()
    return upper.startswith(HLS_NON_CHANNEL_DIRECTIVES)


def has_digit_index_in_path(url):
    """Legacy helper retained from the original source."""
    try:
        path = urlsplit(url).path
    except Exception:
        path = url or ""

    return bool(re.search(r"(?:^|[/_.-])\d+(?:[/_.-]|$)", path))


def _is_channel_extinf(line):
    return bool(re.search(
        r'\b(?:tvg-id|tvg-name|group-title|tvg-logo|radio)\s*=',
        line,
        re.IGNORECASE,
    ))


def parse_m3u_content(content, source_name="unknown"):
    if not isinstance(content, str) or not content.strip():
        raise ValueError("Пустой источник")

    lines = content.splitlines()
    entries = []

    current_meta = None
    current_meta_line = None
    current_directives = []

    malformed = 0
    standalone = 0
    parsed = 0
    skipped_hls_uris = 0

    tvg_re = re.compile(
        r'\btvg-id\s*=\s*"([^"]*)"',
        re.IGNORECASE,
    )

    skip_next_variant_uri = False

    def save(meta, url, line_number, directives):
        nonlocal parsed, standalone

        url = (url or "").strip()
        if not url:
            return

        if meta:
            parts = meta.split(",", 1)
            name = parts[1].strip() if len(parts) > 1 else ""

            match = tvg_re.search(meta)

            key = (
                match.group(1).strip().casefold()
                if match and match.group(1).strip()
                else url.casefold()
            )
        else:
            name = ""
            key = url.casefold()
            standalone += 1

        entries.append({
            "extinf": meta or "",
            "url": url,
            "key": key,
            "name": name,
            "source_line": line_number,
            "source": source_name,
            "directives": list(directives or []),
        })
        parsed += 1

    for line_number, raw_line in enumerate(lines, 1):
        line = raw_line.strip()

        if not line:
            continue

        upper = line.upper()

        # In a master HLS playlist, the next bare URI after STREAM-INF
        # is a variant playlist, not a TV channel.
        if skip_next_variant_uri:
            if line.startswith("#"):
                continue

            skipped_hls_uris += 1
            skip_next_variant_uri = False
            current_meta = None
            current_meta_line = None
            current_directives = []
            continue

        if upper.startswith("#EXT-X-STREAM-INF:"):
            skip_next_variant_uri = True
            current_meta = None
            current_meta_line = None
            current_directives = []
            continue

        # I-frame variant URIs are embedded in URI="...".
        if upper.startswith("#EXT-X-I-FRAME-STREAM-INF:"):
            skipped_hls_uris += 1
            continue

        # HLS segment EXTINF entries are not channel entries.
        if upper.startswith("#EXTINF:"):
            if current_meta is not None:
                malformed += 1

            if not _is_channel_extinf(line):
                current_meta = None
                current_meta_line = None
                current_directives = []
                continue

            current_meta = line
            current_meta_line = line_number
            current_directives = []
            continue

        if line.startswith("#"):
            if current_meta is not None and _is_preserved_directive(line):
                current_directives.append(line)
            continue

        # Do not interpret HLS media segment URIs as standalone channels.
        if _is_probable_hls_segment_uri(line, content):
            skipped_hls_uris += 1
            continue

        save(
            current_meta,
            line,
            current_meta_line if current_meta else line_number,
            current_directives,
        )

        current_meta = None
        current_meta_line = None
        current_directives = []

    if current_meta is not None:
        malformed += 1

        dlog(
            "DREG_TITAN_2_8",
            "M3U_TRAILING_EXTINF_WITHOUT_URL",
            "WARNING",
            source=source_name,
            line=current_meta_line,
        )

    dlog(
        "DREG_SKALA_4_0",
        "M3U_PARSE_SUMMARY",
        source=source_name,
        lines=len(lines),
        parsed=parsed,
        standalone=standalone,
        malformed_extinf=malformed,
        skipped_hls_uris=skipped_hls_uris,
    )

    return entries


def _is_probable_hls_segment_uri(line, content):
    """
    Detect media-segment paths only when the document is clearly an HLS
    media playlist. A channel playlist containing EXT-X-DEFINE alone is
    not classified as an HLS media playlist.
    """

    upper = content.upper()

    media_markers = (
        "#EXT-X-TARGETDURATION",
        "#EXT-X-MEDIA-SEQUENCE",
        "#EXT-X-BYTERANGE",
        "#EXT-X-MAP:",
        "#EXT-X-PART:",
        "#EXT-X-PRELOAD-HINT:",
        "#EXT-X-PLAYLIST-TYPE:VOD",
        "#EXT-X-ENDLIST",
    )

    if not any(marker in upper for marker in media_markers):
        return False

    if re.search(r"\.(?:ts|m4s|cmfv|cmfa|aac|mp4)(?:\?|$)", line, re.I):
        return True

    # Relative HLS media segments may have no extension.
    if not re.match(r"^https?://", line, re.I):
        return True

    return False


# =============================================================================
# DISNEY HLS HANDLER
# =============================================================================

def parse_disney_source(content, source_url):
    """
    Parse a channel-style playlist normally.

    For a raw HLS master/media manifest, retain its manifest URL as one
    logical Disney channel. Do not turn variants or media segments into
    separate channels.
    """

    upper = content.upper()

    hls_markers = (
        "#EXT-X-TARGETDURATION",
        "#EXT-X-MEDIA-SEQUENCE",
        "#EXT-X-STREAM-INF",
        "#EXT-X-PLAYLIST-TYPE",
        "#EXT-X-ENDLIST",
        "#EXT-X-I-FRAME-STREAM-INF",
        "#EXT-X-MAP:",
        "#EXT-X-KEY:",
        "#EXT-X-BYTERANGE:",
        "#EXT-X-PART:",
        "#EXT-X-PRELOAD-HINT:",
        "#EXT-X-DISCONTINUITY",
        "#EXT-X-PROGRAM-DATE-TIME:",
    )

    is_hls_manifest = any(marker in upper for marker in hls_markers)

    has_channel_metadata = bool(re.search(
        r'#EXTINF:[^\r\n]*(?:tvg-id|tvg-name|group-title|tvg-logo)\s*=',
        content,
        re.IGNORECASE,
    ))

    if is_hls_manifest and not has_channel_metadata:
        segment_count = sum(
            1 for line in content.splitlines()
            if line.strip()
            and not line.strip().startswith("#")
        )

        dlog(
            "DREG_TITAN_2_8",
            "DISNEY_HLS_MANIFEST_DETECTED",
            source_url=source_url,
            segment_lines=segment_count,
        )

        return [{
            "extinf": (
                '#EXTINF:-1 group-title="Детские",Disney IPTV RU'
            ),
            "url": source_url,
            "key": source_url.casefold(),
            "name": "Disney IPTV RU",
            "source_line": 1,
            "source": "DISNEY_SOURCE_URL",
            "directives": [],
            "hls_manifest": True,
        }]

    return parse_m3u_content(content, "DISNEY_SOURCE_URL")

# =============================================================================
# TEXT NORMALIZATION / BLACKLIST / CATEGORIES / RTRS
# =============================================================================

def is_blacklisted(title):
    value = (title or "").strip().casefold()
    return any(word.casefold() in value for word in BLACKLIST)


def normalize_channel_text(value):
    clean = (
        (value or "")
        .casefold()
        .replace("ё", "е")
    )

    clean = re.sub(r"[‐-‒–—−_./\\:]+", " ", clean)
    clean = re.sub(r"[^\w\s]", " ", clean, flags=re.UNICODE)

    return re.sub(r"\s+", " ", clean).strip()


def rename_special_channel(name):
    name = (name or "").strip()

    if normalize_channel_text(name) == "scream hd":
        return "scream HD (Крик HD)"

    return name


def _contains_phrase(text, phrase):
    return bool(re.search(
        r"(?<!\w)" + re.escape(phrase) + r"(?!\w)",
        text,
        flags=re.UNICODE,
    ))


_NORMALIZED_RTRS_KEYS = [
    (normalize_channel_text(key), value, key)
    for key, value in RTRS_CHANNELS_MAP.items()
    if normalize_channel_text(key)
]


def match_rtrs(name):
    clean = normalize_channel_text(name)

    if not clean:
        return None

    ordered = sorted(
        _NORMALIZED_RTRS_KEYS,
        key=lambda item: len(item[0]),
        reverse=True,
    )

    for key, value, _original_key in ordered:
        if _contains_phrase(clean, key):
            return value

    return None


def _keyword_match(clean, keyword):
    normalized_keyword = normalize_channel_text(keyword)

    if not normalized_keyword:
        return False

    if normalized_keyword in {
        "rt", "rbc", "bbc", "cnn", "mtv",
        "vh1", "fox", "hbo", "amc", "ctc",
    }:
        return _contains_phrase(clean, normalized_keyword)

    return normalized_keyword in clean


def detect_category(name):
    clean = normalize_channel_text(name)

    for category, keywords in CATEGORY_RULES:
        if any(
            _keyword_match(clean, keyword)
            for keyword in keywords
        ):
            return category

    return "Прочее"


def smart_format_entry(
    name,
    extinf,
    default_group="Стабильные ТВ",
):
    name = rename_special_channel(name)

    if extinf and "," in extinf:
        meta, source_name = extinf.split(",", 1)
        extinf = (
            f"{meta},{rename_special_channel(source_name)}"
        )

    matched = match_rtrs(name)

    if matched:
        group, formatted_name, _order = matched
        meta = (extinf or "#EXTINF:-1").split(",", 1)[0]

        if re.search(r'\bgroup-title="[^"]*"', meta, re.I):
            meta = re.sub(
                r'\bgroup-title="[^"]*"',
                f'group-title="{group}"',
                meta,
                flags=re.I,
            )
        else:
            meta += f' group-title="{group}"'

        return f"{meta},{formatted_name}", group

    if not extinf:
        return (
            f'#EXTINF:-1 group-title="{default_group}",'
            f'{name or "Без названия"}',
            default_group,
        )

    if "," in extinf:
        meta, channel_name = extinf.split(",", 1)
    else:
        meta = extinf
        channel_name = name or "Без названия"

    channel_name = rename_special_channel(channel_name.strip())

    if re.search(r'\bgroup-title="[^"]*"', meta, re.I):
        meta = re.sub(
            r'\bgroup-title="[^"]*"',
            f'group-title="{default_group}"',
            meta,
            flags=re.I,
        )
    else:
        meta += f' group-title="{default_group}"'

    return f"{meta},{channel_name}", default_group


# =============================================================================
# PLAYLIST METADATA / BACKUPS / ATOMIC WRITE
# =============================================================================

def get_build_metadata(
    playlist_schema="3.8",
    total_candidates=0,
    valid_added=0,
):
    return {
        "playlist_schema": playlist_schema,
        "builder_name": SCRIPT_NAME,
        "builder_version": VERSION,
        "builder_code": VERSION_CODE,
        "build_id": BUILD_ID,
        "release_channel": RELEASE_CHANNEL,
        "revision": REVISION,
        "total_candidates": total_candidates,
        "valid_added": valid_added,
        "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
    }


def build_playlist_header(
    target_path,
    total_candidates=0,
    valid_added=0,
    playlist_schema="3.8",
):
    meta = get_build_metadata(
        playlist_schema,
        total_candidates,
        valid_added,
    )

    return [
        "#EXTM3U",
        "# ===== BUILD METADATA BEGIN =====",
        "# ==============================================================================",
        f"# Target File:      {target_path}",
        f"# Playlist Schema:  v{meta['playlist_schema']}",
        f"# Generated At:     {meta['timestamp']}",
        f"# Builder Engine:   {meta['builder_name']}",
        f"# Builder Version:  {meta['builder_version']}",
        f"# VersionCode:      {meta['builder_code']}",
        f"# Build ID:         {meta['build_id']}",
        f"# Release Channel:  {meta['release_channel']}",
        f"# Revision:         {meta['revision']}",
        f"# Pipeline Stats:   Candidates={meta['total_candidates']} "
        f"| Written={meta['valid_added']}",
        "# Validation:       HEAD/GET/ffprobe; inconclusive retained",
        "# Deduplication:    ordinary donor records preserved",
        "# Rebuild:          historical candidates revalidated",
        "# ==============================================================================",
        "# ===== BUILD METADATA END =====",
        "",
    ]


def remove_existing_metadata_header(content):
    result = []
    in_metadata = False
    at_start = True

    for line in content.splitlines():
        stripped = line.strip()

        if stripped == "# ===== BUILD METADATA BEGIN =====":
            in_metadata = True
            continue

        if in_metadata:
            if stripped == "# ===== BUILD METADATA END =====":
                in_metadata = False
            continue

        if at_start:
            if not stripped or stripped == "#EXTM3U":
                continue

            if stripped.startswith((
                "# Generated:",
                "# Project:",
                "# Version:",
                "# Validation:",
            )):
                continue

            at_start = False

        result.append(line)

    return "\n".join(result).lstrip("\n")


def backup_file(path):
    if not os.path.exists(path):
        return None

    root = os.path.join(
        tempfile.gettempdir(),
        "iptv_bot_backups",
    )
    os.makedirs(root, exist_ok=True)

    stamp = time.strftime("%Y%m%d_%H%M%S")
    safe = (
        os.path.abspath(path)
        .replace(":", "")
        .replace(os.sep, "_")
    )

    backup = os.path.join(
        root,
        f"{safe}.bak_{stamp}_{uuid.uuid4().hex[:6]}",
    )

    shutil.copy2(path, backup)

    dlog(
        "DREG_SKALA_4_0",
        "PLAYLIST_BACKUP_CREATED",
        path=path,
        backup=backup,
    )

    print(f"Создан backup вне Git: {backup}")
    return backup


def atomic_write_text(path, content, backup=True):
    """
    Write to a temporary file in the destination directory and replace
    the target atomically. The old file remains intact if writing fails.
    """

    directory = os.path.dirname(path) or "."
    os.makedirs(directory, exist_ok=True)

    if backup and os.path.isfile(path):
        backup_file(path)

    fd, temporary = tempfile.mkstemp(
        prefix=".phoenix-write-",
        suffix=".tmp",
        dir=directory,
    )

    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as output:
            output.write(content)
            output.flush()
            os.fsync(output.fileno())

        os.replace(temporary, path)

        # Best-effort directory sync on POSIX.
        try:
            dir_fd = os.open(directory, os.O_RDONLY)
            try:
                os.fsync(dir_fd)
            finally:
                os.close(dir_fd)
        except Exception:
            pass

    except Exception:
        try:
            os.remove(temporary)
        except OSError:
            pass
        raise


def write_entry_lines(lines, extinf, entry):
    """Write EXTINF, attached directives and the original URL."""
    lines.append((extinf or "#EXTINF:-1").rstrip())

    for directive in entry.get("directives", []):
        lines.append(directive.rstrip())

    lines.append(entry.get("url", "").rstrip())


def entry_from_old_playlist(meta, url, directives, line_number, source):
    meta = (meta or "").strip()
    url = (url or "").strip()

    if not url:
        return None

    name = ""
    if meta and "," in meta:
        name = meta.split(",", 1)[1].strip()

    match = re.search(
        r'\btvg-id\s*=\s*"([^"]*)"',
        meta,
        re.I,
    )

    key = (
        match.group(1).strip().casefold()
        if match and match.group(1).strip()
        else url.casefold()
    )

    return {
        "extinf": meta,
        "url": url,
        "key": key,
        "name": name,
        "source_line": line_number,
        "source": source,
        "directives": list(directives or []),
        "historical": True,
    }


def read_playlist_entries(path):
    """
    Read prior playlist records as historical candidates.

    This does not change ordinary donor deduplication: historical records
    are only collapsed against exact URL duplicates already present in
    the historical file, so a failed donor cannot cause indefinite
    accumulation on every subsequent build.
    """

    if not os.path.isfile(path):
        return []

    try:
        with open(
            path,
            "r",
            encoding="utf-8",
            errors="replace",
        ) as source:
            content = source.read()
    except OSError as exc:
        dlog(
            "DREG_TITAN_2_8",
            "HISTORICAL_PLAYLIST_READ_FAILED",
            "WARNING",
            path=path,
            error=str(exc),
        )
        return []

    lines = content.splitlines()
    entries = []
    current_meta = None
    directives = []
    line_number = 0
    seen_historical_urls = set()
    in_metadata = False

    for index, raw in enumerate(lines, 1):
        line_number = index
        line = raw.strip()

        if not line:
            continue

        if line == "# ===== BUILD METADATA BEGIN =====":
            in_metadata = True
            continue

        if in_metadata:
            if line == "# ===== BUILD METADATA END =====":
                in_metadata = False
            continue

        if line == "#EXTM3U":
            continue

        if line.startswith("#EXTINF:"):
            current_meta = line
            directives = []
            continue

        if line.startswith("#"):
            if current_meta is not None and _is_preserved_directive(line):
                directives.append(line)
            continue

        if not re.match(r"^https?://", line, re.I):
            current_meta = None
            directives = []
            continue

        entry = entry_from_old_playlist(
            current_meta,
            line,
            directives,
            line_number,
            f"HISTORICAL:{path}",
        )

        current_meta = None
        directives = []

        if not entry:
            continue

        normalized = normalize_url_for_compare(entry["url"])

        if normalized in seen_historical_urls:
            continue

        seen_historical_urls.add(normalized)
        entries.append(entry)

    dlog(
        "DREG_SKALA_4_0",
        "HISTORICAL_PLAYLIST_RECOVERED",
        path=path,
        records=len(entries),
    )

    return entries


def merge_historical_candidates(historical, current):
    """
    Historical exact URL duplicates are not accumulated.

    Fresh donor entries are all preserved, including duplicates between
    ordinary donors. If a fresh donor has the same URL as a historical
    record, the historical copy is omitted because the fresh copy is
    already a candidate for this run.
    """

    current_urls = {
        normalize_url_for_compare(item.get("url", ""))
        for item in current
        if item.get("url")
    }

    result = [
        item for item in historical
        if normalize_url_for_compare(item.get("url", "")) not in current_urls
    ]

    result.extend(current)
    return result


# =============================================================================
# STREAM WORKERS
# =============================================================================

def process_single_stream_check_simple(entry):
    return (
        entry
        if check_stream_all(entry.get("url", ""))
        else None
    )


def process_single_stream_check_ffprobe(entry):
    return (
        entry
        if check_stream_all(entry.get("url", ""))
        else None
    )


# =============================================================================
# FULL REBUILD ORDINARY PLAYLISTS — NO DONOR GLOBAL DEDUP
# =============================================================================

def append_all_valid(target_path, donor_entries):
    """
    Legacy function name retained for compatibility.

    The implementation now performs a complete rebuild:
    1. Recover historical records.
    2. Merge with current candidates without donor-to-donor dedup.
    3. Validate every URL through the shared cache.
    4. Write a fresh playlist atomically.
    """

    historical = read_playlist_entries(target_path)
    candidates = merge_historical_candidates(
        historical,
        donor_entries,
    )

    if not candidates:
        dlog(
            "DREG_SKALA_4_0",
            "PLAYLIST_NO_CANDIDATES",
            path=target_path,
        )

        if not os.path.exists(target_path):
            header = build_playlist_header(target_path)
            atomic_write_text(
                target_path,
                "\n".join(header).rstrip() + "\n",
                backup=False,
            )

        return 0

    dlog(
        "DREG_SKALA_4_0",
        "PLAYLIST_REBUILD_START",
        path=target_path,
        current_donors=len(donor_entries),
        historical=len(historical),
        total_candidates=len(candidates),
    )

    valid = []

    with ThreadPoolExecutor(
        max_workers=MAX_STREAM_WORKERS
    ) as executor:
        for result in executor.map(
            process_single_stream_check_simple,
            candidates,
        ):
            if result:
                valid.append(result)

    output_lines = build_playlist_header(
        target_path,
        len(candidates),
        len(valid),
    )

    for entry in valid:
        extinf, _group = smart_format_entry(
            entry.get("name", ""),
            entry.get("extinf", ""),
        )
        write_entry_lines(output_lines, extinf, entry)

    final_text = "\n".join(output_lines).rstrip() + "\n"

    atomic_write_text(target_path, final_text, backup=True)

    dlog(
        "DREG_SKALA_4_0",
        "PLAYLIST_REBUILD_COMPLETE",
        path=target_path,
        current_donors=len(donor_entries),
        historical=len(historical),
        candidates=len(candidates),
        valid=len(valid),
    )

    print(
        f"{target_path}: пересобрано записей {len(valid)} "
        f"(доноры {len(donor_entries)}, старые {len(historical)})"
    )

    return len(valid)


# =============================================================================
# RTRS PLAYLIST BUILDER — SD/HD + THEMATIC GROUPS
# =============================================================================

def _format_category_entry(entry, category):
    name = rename_special_channel(
        entry.get("name", "") or "Без названия"
    )

    old_extinf = entry.get("extinf", "")

    if old_extinf and "," in old_extinf:
        meta, old_name = old_extinf.split(",", 1)
        old_name = rename_special_channel(old_name.strip())

        if re.search(r'\bgroup-title="[^"]*"', meta, re.I):
            meta = re.sub(
                r'\bgroup-title="[^"]*"',
                f'group-title="{category}"',
                meta,
                flags=re.I,
            )
        else:
            meta += f' group-title="{category}"'

        return f"{meta},{old_name or name}"

    return f'#EXTINF:-1 group-title="{category}",{name}'


def build_rtrs_stable(
    donor_entries,
    target_path=TARGET_RTRS_STABLE,
):
    historical = read_playlist_entries(target_path)
    candidates = merge_historical_candidates(
        historical,
        donor_entries,
    )

    rtrs_candidates = []
    other_candidates = []

    for entry in candidates:
        candidate = dict(entry)
        matched = match_rtrs(entry.get("name", ""))

        if matched:
            candidate["_rtrs"] = matched
            rtrs_candidates.append(candidate)
        else:
            other_candidates.append(candidate)

    dlog(
        "DREG_SKALA_4_0",
        "RTRS_CLASSIFICATION",
        total=len(candidates),
        current_donors=len(donor_entries),
        historical=len(historical),
        rtrs=len(rtrs_candidates),
        other=len(other_candidates),
    )

    valid_rtrs = []
    valid_other = []

    with ThreadPoolExecutor(
        max_workers=MAX_RTRS_WORKERS
    ) as executor:
        for result in executor.map(
            process_single_stream_check_ffprobe,
            rtrs_candidates,
        ):
            if result:
                valid_rtrs.append(result)

        for result in executor.map(
            process_single_stream_check_ffprobe,
            other_candidates,
        ):
            if result:
                valid_other.append(result)

    slots = defaultdict(list)

    for entry in valid_rtrs:
        group, base_name, order = entry["_rtrs"]
        slots[(order, base_name, group)].append(entry)

    lines = []
    total = 0

    if valid_rtrs:
        lines.append("# ===== РТРС SD / РТРС HD =====")

        for (order, base_name, group), variants in sorted(
            slots.items(),
            key=lambda item: (item[0][0], item[0][1]),
        ):
            prefix, _, rest = base_name.partition(" ")

            for index, entry in enumerate(variants):
                display_name = (
                    base_name
                    if index == 0
                    else f"{prefix}.{index} {rest}"
                )

                extinf = (
                    f'#EXTINF:-1 group-title="{group}",'
                    f"{display_name}"
                )

                write_entry_lines(lines, extinf, entry)
                total += 1

    by_category = defaultdict(list)

    for entry in valid_other:
        category = detect_category(entry.get("name", ""))
        by_category[category].append(entry)

    if valid_other:
        lines.append("")
        lines.append("# ===== Тематические группы =====")

        for category in CATEGORY_ORDER:
            if category not in by_category:
                continue

            lines.append(f"# --- {category} ---")

            for entry in by_category[category]:
                extinf = _format_category_entry(entry, category)
                write_entry_lines(lines, extinf, entry)
                total += 1

            lines.append("")

    if total == 0 and os.path.exists(target_path):
        print(
            "Нет проверенных RTRS-кандидатов. "
            "Старый RTRS-файл не будет заменён пустым."
        )

        dlog(
            "DREG_SKALA_4_0",
            "RTRS_EMPTY_REBUILD_PROTECTED",
            path=target_path,
            candidates=len(candidates),
        )
        return 0

    header = build_playlist_header(
        target_path,
        len(candidates),
        total,
    )

    atomic_write_text(
        target_path,
        "\n".join(header + lines).rstrip()