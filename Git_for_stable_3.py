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
        "\n".join(header + lines).rstrip() + "\n",
        backup=True,
    )

    dlog(
        "DREG_SKALA_4_0",
        "RTRS_WRITE_COMPLETE",
        path=target_path,
        rtrs_valid=len(valid_rtrs),
        other_valid=len(valid_other),
        written=total,
    )

    print(f"В {target_path} записано потоков: {total}")
    return total


# =============================================================================
# SOURCE WORKERS
# =============================================================================

def fetch_source_worker(source_tuple):
    name, url, _legacy_filter_flag = source_tuple

    if not url or not url.strip():
        dlog(
            "DREG_SKALA_4_0",
            "DONOR_SKIPPED",
            "WARNING",
            source=name,
            reason="empty_url",
        )
        return name, []

    dlog(
        "DREG_SKALA_4_0",
        "DONOR_START",
        source=name,
        url=url,
    )

    print(f"Загрузка {name}: {url}")
    raw = fetch_url(url)

    if not raw:
        return name, []

    try:
        if name == "DISNEY_SOURCE_URL":
            entries = parse_disney_source(raw, url)
        else:
            entries = parse_m3u_content(raw, name)

    except Exception as exc:
        dlog(
            "DREG_SKALA_4_0",
            "DONOR_PARSE_FAILED",
            "ERROR",
            source=name,
            error=str(exc),
        )
        return name, []

    filtered = []
    excluded_18 = 0

    for entry in entries:
        if is_blacklisted(entry.get("name", "")):
            excluded_18 += 1
            continue

        entry["source"] = name
        filtered.append(entry)

    dlog(
        "DREG_SKALA_4_0",
        "DONOR_PARSE_COMPLETE",
        source=name,
        parsed=len(entries),
        excluded_18=excluded_18,
        accepted=len(filtered),
    )

    print(
        f"{name}: распознано {len(entries)}, "
        f"исключено 18+ {excluded_18}, "
        f"принято {len(filtered)}"
    )

    return name, filtered


# =============================================================================
# HVK CONTROL — UNIQUE URL FALLBACK
# =============================================================================

def normalize_url_for_compare(url):
    """
    Normalize only URL scheme and hostname.

    Preserve path and query exactly, including case-sensitive paths,
    catch-up parameters and archive offsets. Remove fragments.
    """

    value = (url or "").strip()

    try:
        parsed = urlsplit(value)

        if not parsed.scheme or not parsed.netloc:
            return value

        scheme = parsed.scheme.lower()
        hostname = (parsed.hostname or "").lower()

        if ":" in hostname and not hostname.startswith("["):
            hostname = f"[{hostname}]"

        port = parsed.port

        if port and not (
            (scheme == "http" and port == 80)
            or (scheme == "https" and port == 443)
        ):
            hostname = f"{hostname}:{port}"

        if parsed.username is not None:
            auth = parsed.username

            if parsed.password is not None:
                auth += ":" + parsed.password

            hostname = auth + "@" + hostname

        return urlunsplit((
            scheme,
            hostname,
            parsed.path,
            parsed.query,
            "",
        ))

    except Exception:
        return value


def process_hvk_control(existing_entries):
    """
    HVK is not an ordinary donor.

    Compare normalized URLs against all previous donors.
    Accept only unique fallback URLs. Do not deduplicate ordinary donors.
    """

    name = "HVK_CONTROL_SOURCE_URL"
    raw = fetch_url(HVK_CONTROL_SOURCE_URL)

    if not raw:
        dlog(
            "DREG_SKALA_4_0",
            "HVK_CONTROL_UNAVAILABLE",
            "WARNING",
            url=HVK_CONTROL_SOURCE_URL,
        )
        return []

    try:
        entries = parse_m3u_content(raw, name)
    except Exception as exc:
        dlog(
            "DREG_SKALA_4_0",
            "HVK_CONTROL_PARSE_FAILED",
            "ERROR",
            error=str(exc),
        )
        return []

    known = {
        normalize_url_for_compare(item.get("url", ""))
        for item in existing_entries
    }

    accepted = []
    duplicates = 0
    excluded_18 = 0
    empty_urls = 0

    for entry in entries:
        if is_blacklisted(entry.get("name", "")):
            excluded_18 += 1
            continue

        normalized = normalize_url_for_compare(
            entry.get("url", "")
        )

        if not normalized:
            empty_urls += 1
            continue

        if normalized in known:
            duplicates += 1
            continue

        entry["source"] = name
        accepted.append(entry)
        known.add(normalized)

    dlog(
        "DREG_SKALA_4_0",
        "HVK_CONTROL_COMPLETE",
        parsed=len(entries),
        duplicates_skipped=duplicates,
        unique_fallback=len(accepted),
        excluded_18=excluded_18,
        empty_urls=empty_urls,
    )

    print(
        f"HVK control: записей {len(entries)}; "
        f"пересечений пропущено {duplicates}; "
        f"уникальных добавлено {len(accepted)}; "
        f"18+ исключено {excluded_18}"
    )

    return accepted


# =============================================================================
# DONOR CONFIGURATION — 29 NORMAL + HVK CONTROL
# =============================================================================

def build_source_list():
    return [
        ("SOURCE_URL", SOURCE_URL, False),
        ("SECOND_SOURCE_URL", SECOND_SOURCE_URL, True),
        ("THIRD_SOURCE_URL", THIRD_SOURCE_URL, True),
        ("TEST_CHANNELS_URL", TEST_CHANNELS_URL, False),
        ("FIFTH_SOURCE_URL", FIFTH_SOURCE_URL, False),
        ("SIXTH_SOURCE_URL", SIXTH_SOURCE_URL, False),
        ("SEVENTH_SOURCE_URL", SEVENTH_SOURCE_URL, False),
        ("EIGHTH_SOURCE_URL", EIGHTH_SOURCE_URL, False),
        ("NINTH_SOURCE_URL", NINTH_SOURCE_URL, False),
        ("CHEBUR_SOURCE_URL", CHEBUR_SOURCE_URL, False),
        ("ELEVENTH_SOURCE_URL", ELEVENTH_SOURCE_URL, False),
        ("TWELFTH_SOURCE_URL", TWELFTH_SOURCE_URL, False),
        ("DISNEY_SOURCE_URL", DISNEY_SOURCE_URL, False),
        (
            "CHANNELS_INVENTORY_SOURCE_URL",
            CHANNELS_INVENTORY_SOURCE_URL,
            False,
        ),
        ("ALISKA_SOURCE_URL", ALISKA_SOURCE_URL, False),
        ("VASIL_SOURCE_URL", VASIL_SOURCE_URL, False),
        ("OSOBO_B_SOURCE_URL", OSOBO_B_SOURCE_URL, False),
        ("OSOBO_DDD_SOURCE_URL", OSOBO_DDD_SOURCE_URL, False),
        ("OSOBO_HH1_SOURCE_URL", OSOBO_HH1_SOURCE_URL, False),
        ("OSOBO_HH_SOURCE_URL", OSOBO_HH_SOURCE_URL, False),
        ("OSOBO_PL1_SOURCE_URL", OSOBO_PL1_SOURCE_URL, False),
        ("OSOBO_RAPID_SOURCE_URL", OSOBO_RAPID_SOURCE_URL, False),
        ("OSOBO_RO_SOURCE_URL", OSOBO_RO_SOURCE_URL, False),
        ("OSOBO_T_SOURCE_URL", OSOBO_T_SOURCE_URL, False),
        ("OSOBO_CHANNELS_SOURCE_URL", OSOBO_CHANNELS_SOURCE_URL, False),
        ("OSOBO_LIST_SOURCE_URL", OSOBO_LIST_SOURCE_URL, False),
        ("OSOBO_PLAYLIST2_SOURCE_URL", OSOBO_PLAYLIST2_SOURCE_URL, False),
        ("OSOBO_PLAYLIST_SOURCE_URL", OSOBO_PLAYLIST_SOURCE_URL, False),
        ("OSOBO_WET_SOURCE_URL", OSOBO_WET_SOURCE_URL, False),
    ]


# =============================================================================
# INDEPENDENT MP3 PROFILE BUILDERS
# =============================================================================

def fetch_mp3_profile_candidates(profile_key, profile):
    """
    Fetch only the configured sources for this profile.

    No guessed radio lineup, frequencies, muxes or mappings are inserted.
    """

    sources = profile.get("sources", [])
    candidates = []

    if not sources:
        dlog(
            "DREG_SKALA_4_0",
            "MP3_PROFILE_UNCONFIGURED",
            profile=profile_key,
            target=profile["target"],
        )
        print(
            f"MP3 {profile_key}: источники не заданы; "
            "профиль оставлен без изменений."
        )
        return []

    for index, url in enumerate(sources, 1):
        source_name = f"MP3_{profile_key}_SOURCE_{index}"
        raw = fetch_url(url)

        if not raw:
            continue

        try:
            entries = parse_m3u_content(raw, source_name)
        except Exception as exc:
            dlog(
                "DREG_TITAN_2_8",
                "MP3_PROFILE_PARSE_FAILED",
                "WARNING",
                profile=profile_key,
                source=url,
                error=str(exc),
            )
            continue

        for entry in entries:
            if is_blacklisted(entry.get("name", "")):
                continue
            entry["source"] = source_name
            entry["mp3_profile"] = profile_key
            candidates.append(entry)

    dlog(
        "DREG_SKALA_4_0",
        "MP3_PROFILE_FETCH_COMPLETE",
        profile=profile_key,
        sources=len(sources),
        candidates=len(candidates),
    )

    return candidates


def build_mp3_profile(profile_key, profile):
    """
    Rebuild one isolated MP3 profile.

    Historical candidates are read only from this profile's own target.
    No candidate can leak between Moscow, Sevastopol and IPTV targets.
    """

    target = profile["target"]

    if not profile.get("sources"):
        # Empty profile must not erase a previously configured result.
        if not os.path.exists(target):
            header = build_playlist_header(target, 0, 0)
            atomic_write_text(
                target,
                "\n".join(header).rstrip() + "\n",
                backup=False,
            )
        return 0

    current = fetch_mp3_profile_candidates(profile_key, profile)
    historical = read_playlist_entries(target)
    candidates = merge_historical_candidates(historical, current)

    if not candidates:
        dlog(
            "DREG_SKALA_4_0",
            "MP3_PROFILE_EMPTY_PROTECTED",
            profile=profile_key,
            target=target,
        )
        return 0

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

    if not valid and os.path.exists(target):
        dlog(
            "DREG_SKALA_4_0",
            "MP3_PROFILE_NO_VALID_RECORDS_PRESERVED",
            profile=profile_key,
            target=target,
            candidates=len(candidates),
        )
        return 0

    lines = build_playlist_header(
        target,
        len(candidates),
        len(valid),
    )

    for entry in valid:
        old_extinf = entry.get("extinf", "")
        name = entry.get("name", "") or "Без названия"

        if old_extinf and "," in old_extinf:
            meta, old_name = old_extinf.split(",", 1)
            if re.search(r'\bgroup-title="[^"]*"', meta, re.I):
                meta = re.sub(
                    r'\bgroup-title="[^"]*"',
                    f'group-title="{profile["group"]}"',
                    meta,
                    flags=re.I,
                )
            else:
                meta += f' group-title="{profile["group"]}"'
            extinf = f"{meta},{old_name.strip() or name}"
        else:
            extinf = (
                f'#EXTINF:-1 group-title="{profile["group"]}",{name}'
            )

        write_entry_lines(lines, extinf, entry)

    atomic_write_text(
        target,
        "\n".join(lines).rstrip() + "\n",
        backup=True,
    )

    dlog(
        "DREG_SKALA_4_0",
        "MP3_PROFILE_REBUILD_COMPLETE",
        profile=profile_key,
        target=target,
        candidates=len(candidates),
        valid=len(valid),
    )

    print(
        f"MP3 {profile_key}: записано {len(valid)} "
        f"в {target}"
    )

    return len(valid)


def build_mp3_profiles():
    total = 0

    for profile_key, profile in MP3_PROFILES.items():
        try:
            total += build_mp3_profile(profile_key, profile)
        except Exception as exc:
            dlog(
                "DREG_TITAN_2_8",
                "MP3_PROFILE_FAILED",
                "ERROR",
                profile=profile_key,
                error=str(exc),
            )
            print(f"Ошибка MP3-профиля {profile_key}: {exc}")

    return total

# =============================================================================
# FINAL M3U PARSER OVERRIDE — SIMPLE EXTINF + HLS SAFETY
# =============================================================================

def parse_m3u_content(content, source_name="unknown"):
    """
    Final parser implementation.

    Ordinary M3U:
        #EXTINF:-1,Channel name
        https://server/channel.m3u8

    is a valid channel even without tvg-id/group-title.

    HLS media playlists:
        #EXTINF:6.0,
        segment001.ts

    are not converted into TV channels.

    Master playlist variant URIs are skipped.
    """

    if not isinstance(content, str) or not content.strip():
        raise ValueError("Пустой источник")

    lines = content.splitlines()
    upper_content = content.upper()

    hls_media_document = any(
        marker in upper_content
        for marker in (
            "#EXT-X-TARGETDURATION:",
            "#EXT-X-MEDIA-SEQUENCE:",
            "#EXT-X-BYTERANGE:",
            "#EXT-X-MAP:",
            "#EXT-X-PART:",
            "#EXT-X-PRELOAD-HINT:",
            "#EXT-X-PLAYLIST-TYPE:VOD",
            "#EXT-X-ENDLIST",
        )
    )

    entries = []
    current_meta = None
    current_meta_line = None
    current_directives = []

    malformed = 0
    standalone = 0
    parsed = 0
    skipped_hls_uris = 0
    skip_next_variant_uri = False

    tvg_re = re.compile(
        r'\btvg-id\s*=\s*"([^"]*)"',
        re.IGNORECASE,
    )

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

        if upper.startswith("#EXT-X-I-FRAME-STREAM-INF:"):
            skipped_hls_uris += 1
            continue

        if upper.startswith("#EXTINF:"):
            if current_meta is not None:
                malformed += 1

            # In a known HLS media document, a bare EXTINF describes
            # a media segment. A channel-style EXTINF with metadata
            # remains a channel candidate.
            if (
                hls_media_document
                and not _is_channel_extinf(line)
            ):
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

        if (
            hls_media_document
            and _is_probable_hls_segment_uri(line, content)
        ):
            skipped_hls_uris += 1
            current_meta = None
            current_meta_line = None
            current_directives = []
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
        hls_media_document=hls_media_document,
    )

    return entries


# =============================================================================
# GIT PUBLICATION
# =============================================================================

def publish_changes(modified_files, added_total):
    """
    Publish playlist outputs and optional split DREG journals.

    DREG is closed before staging, making the staged journal snapshot stable.
    Logs are never staged in SKIP_PUSH mode.
    """

    include_logs = bool(
        DREG_INCLUDE_IN_GIT and not SKIP_PUSH
    )

    dlog(
        "DREG_SKALA_4_0",
        "GIT_PUBLICATION_PREPARE",
        branch=TARGET_PUSH_BRANCH,
        playlist_files=modified_files,
        include_dreg_logs=include_logs,
    )

    stop_dreg_for_git()

    git_files = list(modified_files)

    if include_logs:
        git_files.extend(get_dreg_files())

    git_files = list(dict.fromkeys(
        path for path in git_files
        if path and os.path.isfile(path)
    ))

    if not git_files:
        print("Нет файлов для публикации.")
        return 0

    run(["git", "add", "--"] + git_files, check=True)

    staged = run(
        ["git", "diff", "--cached", "--quiet"],
        check=False,
    )

    if staged.returncode == 0:
        print("Нет staged-изменений; коммит не создаётся.")
        return 0

    if staged.returncode not in (0, 1):
        raise RuntimeError(
            "git diff --cached завершился с кодом "
            f"{staged.returncode}"
        )

    commit_msg = (
        f"chore: Phoenix Baryshnikov {VERSION} "
        f"({REVISION}) — 30-source IPTV + split DREG"
    )

    run(["git", "commit", "-m", commit_msg], check=True)

    run(
        ["git", "push", "origin", TARGET_PUSH_BRANCH],
        check=True,
    )

    print(
        f"Успешно опубликовано в ветку {TARGET_PUSH_BRANCH}: "
        f"{VERSION}"
    )
    print(f"Build ID: {BUILD_ID}")
    print(f"Revision: {REVISION}")
    print(f"Добавлено записей: {added_total}")

    return 0


# =============================================================================
# GIT PREFLIGHT
# =============================================================================

def git_preflight():
    """
    Local-only mode must not require a clean Git tree and must not checkout,
    fetch or pull any branch.

    Publishing mode requires a clean working tree before branch preparation.
    """

    if not shutil.which("git"):
        raise RuntimeError("Git не найден в PATH")

    if SKIP_PUSH:
        print(
            "SKIP_PUSH=true — Git preflight публикации пропущен. "
            "Локальные изменения не блокируют сборку."
        )
        return

    if not git_is_clean():
        raise RuntimeError(
            "Рабочее дерево Git не чистое. "
            "Перед публикацией сохраните или закоммитьте изменения."
        )

    print(f"Подготовка ветки публикации: {TARGET_PUSH_BRANCH}")
    ensure_on_branch(TARGET_PUSH_BRANCH)


# =============================================================================
# BUILD TARGET HELPERS
# =============================================================================

def target_is_ready(path):
    return os.path.isfile(path) and os.path.getsize(path) > 0


def collect_modified_targets(paths):
    result = []

    for path in paths:
        if target_is_ready(path):
            result.append(path)

    return result


def print_source_summary(sources, source_counts):
    print("\nСводка по источникам:")

    for source in sources:
        name = source[0]
        print(f"  {name}: {source_counts.get(name, 0)}")

    print(
        "  HVK_CONTROL_SOURCE_URL: "
        f"{source_counts.get('HVK_CONTROL_SOURCE_URL', 0)}"
    )


# =============================================================================
# MAIN
# =============================================================================

def main():
    """
    Full build sequence:
      1. Git preflight only when publication is enabled.
      2. DREG initialization.
      3. ffprobe bootstrap.
      4. Parallel download of 29 ordinary donors.
      5. HVK unique-URL fallback.
      6. Rebuild the three ordinary playlists.
      7. Rebuild RTRS SD/HD and thematic playlist.
      8. Build independent MP3 profiles when configured.
      9. Local completion or Git publication.
    """

    try:
        git_preflight()
    except Exception as exc:
        print(f"Ошибка предварительной подготовки Git: {exc}")
        return 1

    start_dreg()

    dlog(
        "DREG_SKALA_4_0",
        "BUILD_CONFIGURATION",
        version=VERSION,
        version_code=VERSION_CODE,
        build_id=BUILD_ID,
        channel=RELEASE_CHANNEL,
        revision=REVISION,
        skip_push=SKIP_PUSH,
        target_branch=TARGET_PUSH_BRANCH,
        dreg_include_in_git=DREG_INCLUDE_IN_GIT,
        source_count=30,
        ordinary_source_count=29,
        hvk_source_count=1,
        mp3_profiles=list(MP3_PROFILES.keys()),
    )

    try:
        if SKIP_PUSH:
            print(
                "SKIP_PUSH=true — публикация отключена; "
                "DREG-журналы остаются локальными."
            )

        # ---------------------------------------------------------------------
        # ffprobe preparation.
        # ---------------------------------------------------------------------

        if not ensure_ffprobe():
            raise RuntimeError(
                "ffprobe недоступен: невозможно выполнить проверку"
            )

        # ---------------------------------------------------------------------
        # Parallel ordinary donors.
        # ---------------------------------------------------------------------

        sources = build_source_list()

        donor_entries = []
        source_counts = {}

        dlog(
            "DREG_SKALA_4_0",
            "DONOR_BATCH_START",
            normal_sources=len(sources),
            hvk_mode="unique_fallback_after_other_donors",
        )

        print(
            f"Запуск параллельной загрузки {len(sources)} "
            "основных доноров; HVK будет обработан отдельно."
        )

        with ThreadPoolExecutor(
            max_workers=min(MAX_SOURCE_WORKERS, len(sources))
        ) as executor:

            future_map = {
                executor.submit(fetch_source_worker, source): source[0]
                for source in sources
            }

            for future in as_completed(future_map):
                source_name = future_map[future]

                try:
                    name, entries = future.result()

                    source_counts[name] = len(entries)
                    donor_entries.extend(entries)

                    dlog(
                        "DREG_SKALA_4_0",
                        "DONOR_MERGED",
                        source=name,
                        records=len(entries),
                        pool_size=len(donor_entries),
                    )

                except Exception as exc:
                    source_counts[source_name] = 0

                    dlog(
                        "DREG_SKALA_4_0",
                        "DONOR_WORKER_EXCEPTION",
                        "ERROR",
                        source=source_name,
                        error=str(exc),
                    )

                    print(f"Ошибка донора {source_name}: {exc}")

        # ---------------------------------------------------------------------
        # HVK fallback. It compares only with ordinary donor URLs.
        # ---------------------------------------------------------------------

        hvk_entries = process_hvk_control(donor_entries)
        donor_entries.extend(hvk_entries)

        source_counts["HVK_CONTROL_SOURCE_URL"] = len(hvk_entries)

        print_source_summary(sources, source_counts)

        print(f"\nВсего новых кандидатов: {len(donor_entries)}")
        print("Глобальная дедупликация обычных доноров отключена.")
        print("HVK: контроль уникальных URL включён.")

        dlog(
            "DREG_SKALA_4_0",
            "GLOBAL_POOL_READY",
            records=len(donor_entries),
            sources_with_records=sum(
                1 for count in source_counts.values() if count
            ),
            global_deduplication=False,
            hvk_unique_fallback=True,
        )

        # ---------------------------------------------------------------------
        # Rebuild ordinary playlist targets.
        #
        # A failed donor does not cause historical records to disappear:
        # old records are recovered from each target and revalidated.
        # ---------------------------------------------------------------------

        modified = []
        added_total = 0

        ordinary_targets = (
            TARGET_MIR,
            TARGET_STABLE_LEGACY,
            TARGET_STABLE,
        )

        for target in ordinary_targets:
            old_exists = os.path.exists(target)

            added = append_all_valid(target, donor_entries)
            added_total += added

            if target_is_ready(target):
                modified.append(target)
            elif old_exists:
                # A pre-existing nonempty file should not be replaced by
                # an empty output; append_all_valid protects this case.
                pass

        # ---------------------------------------------------------------------
        # RTRS SD/HD + thematic output.
        # ---------------------------------------------------------------------

        rtrs_added = build_rtrs_stable(
            donor_entries,
            TARGET_RTRS_STABLE,
        )

        added_total += rtrs_added

        if target_is_ready(TARGET_RTRS_STABLE):
            modified.append(TARGET_RTRS_STABLE)

        # ---------------------------------------------------------------------
        # Independent MP3 profiles.
        # ---------------------------------------------------------------------

        mp3_added = build_mp3_profiles()
        added_total += mp3_added

        for profile in MP3_PROFILES.values():
            target = profile["target"]
            if target_is_ready(target):
                modified.append(target)

        modified = list(dict.fromkeys(modified))

        # ---------------------------------------------------------------------
        # Build summary.
        # ---------------------------------------------------------------------

        dlog(
            "DREG_SKALA_4_0",
            "BUILD_SUMMARY",
            candidate_count=len(donor_entries),
            added_count=added_total,
            modified_files=modified,
            source_counts=source_counts,
            stream_cache_entries=len(_STREAM_CHECK_CACHE),
            mp3_added=mp3_added,
        )

        print("\nИТОГ СБОРКИ")
        print(f"Кандидатов новых доноров: {len(donor_entries)}")
        print(f"Записей в пересобранных файлах: {added_total}")
        print(f"Файлы: {modified}")
        print(
            "Проверок URL в кэше: "
            f"{len(_STREAM_CHECK_CACHE)}"
        )

        # ---------------------------------------------------------------------
        # Local-only mode.
        # ---------------------------------------------------------------------

        if SKIP_PUSH:
            print("\nЛокальная сборка завершена.")
            print("Commit/push не выполнялись.")
            print("DREG-журналы сохранены в logs/ отдельными частями.")

            dlog(
                "DREG_SKALA_4_0",
                "LOCAL_BUILD_COMPLETE",
                added=added_total,
                modified=modified,
                logs_published=False,
                logs_local=True,
            )

            return 0

        # ---------------------------------------------------------------------
        # Publish mode.
        # DREG logs may be published even when playlists did not change.
        # ---------------------------------------------------------------------

        if not modified:
            print(
                "\nПлейлисты не изменились. "
                "Проверяется публикация DREG-журналов."
            )

            dlog(
                "DREG_SKALA_4_0",
                "NO_PLAYLIST_CHANGES",
            )

        return publish_changes(
            modified,
            added_total,
        )

    except Exception as exc:
        dlog(
            "DREG_SKALA_4_0",
            "BUILD_FATAL",
            "ERROR",
            error=str(exc),
        )

        print(f"КРИТИЧЕСКАЯ ОШИБКА СБОРКИ: {exc}")
        return 1

    finally:
        if DREG is not None:
            try:
                stop_dreg_for_git()
            except Exception:
                pass


if __name__ == "__main__":
    sys.exit(main())