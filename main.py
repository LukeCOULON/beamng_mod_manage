import os
import sys
import json
import time
import shutil
import zipfile
import logging
import re
import webbrowser
import ctypes
import tempfile
import subprocess
import urllib.request
import urllib.error

from pathlib import Path
from datetime import datetime


# ============================================================
# CONFIGURATION
# ============================================================

BASE_DIR = Path(__file__).resolve().parent

CONFIG_FILE = BASE_DIR / "config.json"
REGISTRY_FILE = BASE_DIR / "mods_registry.json"

VERSIONS_DIR = BASE_DIR / "versions"
LOG_FILE = BASE_DIR / "beamng_loader.log"
VERSION_FILE = BASE_DIR / "version.txt"
UPDATER_REPOSITORY = "LukeCOULON/beamng_mod_manage"
GITHUB_API_URL = f"https://api.github.com/repos/{UPDATER_REPOSITORY}"


# ============================================================
# COULEURS CONSOLE
# ============================================================

class C:
    RESET = "\033[0m"
    BOLD = "\033[1m"
    DIM = "\033[2m"

    BLACK = "\033[30m"
    RED = "\033[91m"
    GREEN = "\033[92m"
    YELLOW = "\033[93m"
    BLUE = "\033[94m"
    MAGENTA = "\033[95m"
    CYAN = "\033[96m"
    WHITE = "\033[97m"


def enable_ansi():
    if os.name == "nt":
        os.system("")


def color(text, code):
    return f"{code}{text}{C.RESET}"


def clear():
    os.system("cls" if os.name == "nt" else "clear")


def pause():
    input(color("\n  Appuie sur Entrée pour continuer...", C.DIM))


def now():
    return datetime.now().isoformat(timespec="seconds")


def prompt_choice(label="  Choix", minimum=0, maximum=None):

    while True:
        try:
            value = input(f"{label} : ").strip()
            if not value:
                continue

            choice = int(value)
            if choice < minimum:
                raise ValueError
            if maximum is not None and choice > maximum:
                raise ValueError
            return choice
        except (EOFError, KeyboardInterrupt):
            raise
        except ValueError:
            warning("Saisie invalide.")


# ============================================================
# LOGS
# ============================================================

logging.basicConfig(
    filename=LOG_FILE,
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
    encoding="utf-8"
)


def log_error(context, exc):
    logging.exception("%s : %s", context, exc)


def success(message):
    print(color(f"  [OK] {message}", C.GREEN))


def warning(message):
    print(color(f"  [!] {message}", C.YELLOW))


def error(message):
    print(color(f"  [ERREUR] {message}", C.RED))


def format_bytes(size):

    try:
        size = int(size)
    except (TypeError, ValueError, OSError):
        return "Inconnue"

    if size >= 1024 ** 3:
        return f"{size / (1024 ** 3):.2f} Go"
    if size >= 1024 ** 2:
        return f"{size / (1024 ** 2):.2f} Mo"
    if size >= 1024:
        return f"{size / 1024:.2f} Ko"
    return f"{size} octets"


def vehicle_generation_label(years):

    if not isinstance(years, dict):
        if not is_unknown_vehicle_value(years):
            return str(years)
        return "Non détectée"

    generation = years.get("generation") or years.get("gen")
    if not is_unknown_vehicle_value(generation):
        return str(generation)

    minimum = years.get("min") or years.get("start")
    maximum = years.get("max") or years.get("end")

    if not is_unknown_vehicle_value(minimum):
        if is_unknown_vehicle_value(maximum) or str(minimum) == str(maximum):
            return str(minimum)
        return f"{minimum}-{maximum}"

    if not is_unknown_vehicle_value(maximum):
        return str(maximum)

    return "Non détectée"


# ============================================================
# AFFICHAGE
# ============================================================

def header(title="BEAMNG MOD LOADER"):

    clear()

    width = 56
    inner_width = width - 2

    title = title[:inner_width].center(inner_width)

    print(color("╔" + "═" * inner_width + "╗", C.CYAN))
    print(color("║" + " " * inner_width + "║", C.CYAN))

    print(color("║" + "ARLU MOD LOADER".center(inner_width) + "║", C.CYAN))

    print(color("╠" + "═" * inner_width + "╣", C.CYAN))

    print(color("║" + title + "║", C.CYAN))

    print(color("╚" + "═" * inner_width + "╝", C.CYAN))
    print()


# ============================================================
# BARRE DE PROGRESSION
# ============================================================

def format_time(seconds):

    seconds = max(0, int(seconds))

    minutes, seconds = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)

    if hours:
        return f"{hours}h {minutes:02d}m {seconds:02d}s"

    if minutes:
        return f"{minutes}m {seconds:02d}s"

    return f"{seconds}s"


class Progress:

    def __init__(self, total, title="TRAITEMENT"):

        self.total = max(total, 1)
        self.title = title
        self.current = 0
        self.start = time.time()

    def update(self, current, filename=""):

        self.current = current

        elapsed = time.time() - self.start

        percentage = min(
            100,
            int((current / self.total) * 100)
        )

        if current > 0:
            speed = current / max(elapsed, 0.001)
            remaining = (self.total - current) / speed
        else:
            remaining = 0

        filled = int(percentage / 5)

        bar = "█" * filled + "░" * (20 - filled)

        line = (
            f"\r{C.CYAN}{self.title}{C.RESET} "
            f"[{C.GREEN}{bar}{C.RESET}] "
            f"{percentage:3d}% "
            f"({current}/{self.total}) "
            f"ETA : {format_time(remaining)}"
        )

        sys.stdout.write(line[:90].ljust(90))
        sys.stdout.flush()

        if filename:
            print(
                f"\n{C.DIM}  Analyse : {filename}{C.RESET}",
                end=""
            )

        if current >= self.total:
            print()

    def finish(self):

        elapsed = time.time() - self.start

        print(
            color(
                f"\n  [OK] Terminé en {format_time(elapsed)}",
                C.GREEN + C.BOLD
            )
        )


# ============================================================
# CONFIGURATION JSON
# ============================================================

DEFAULT_CONFIG = {
    "beamng_mods_dir": (
        "C:\\Program Files (x86)\\Steam\\steamapps\\common"
        "\\BeamNG.drive\\mods"
    ),
    "beamng_profile_dir": (
        "C:\\Users\\"
        + os.environ.get("USERNAME", "")
        + "\\Documents\\BeamNG.drive"
    ),
    "auto_clean_caches": True,
    "auto_update": True,
    "categories": {
        "vehicle": "vehicules",
        "ui": "ui-pluging",
        "map": "map"
    },
}


def load_config():

    if not CONFIG_FILE.exists():

        save_json(CONFIG_FILE, DEFAULT_CONFIG)

        return DEFAULT_CONFIG.copy()

    try:

        with open(CONFIG_FILE, "r", encoding="utf-8") as file:
            config = json.load(file)

        if not isinstance(config, dict):
            raise ValueError("Le fichier de configuration doit contenir un objet JSON.")

        for key, value in DEFAULT_CONFIG.items():
            if key not in config:
                config[key] = value.copy() if isinstance(value, dict) else value

        if isinstance(config.get("categories"), dict):
            for key, value in DEFAULT_CONFIG["categories"].items():
                config["categories"].setdefault(key, value)
        else:
            config["categories"] = DEFAULT_CONFIG["categories"].copy()

        return config

    except Exception as exc:

        log_error("Lecture de config.json", exc)

        error("Impossible de lire config.json.")

        return DEFAULT_CONFIG.copy()


def save_json(path, data):

    path = Path(path)

    path.parent.mkdir(parents=True, exist_ok=True)

    temporary = path.with_suffix(path.suffix + ".tmp")

    try:
        with open(temporary, "w", encoding="utf-8") as file:
            json.dump(
                data,
                file,
                indent=4,
                ensure_ascii=False
            )
            file.flush()
            os.fsync(file.fileno())

        temporary.replace(path)
    except Exception as exc:
        temporary.unlink(missing_ok=True)
        raise OSError(f"Impossible d'écrire {path.name}") from exc


# ============================================================
# MISE A JOUR AUTOMATIQUE
# ============================================================

def read_local_version():

    try:
        return VERSION_FILE.read_text(encoding="utf-8").strip()
    except OSError:
        return "0.0.0"


def github_request(url):

    request = urllib.request.Request(
        url,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": "BeamNG-Mod-Loader-Updater",
        },
    )

    with urllib.request.urlopen(request, timeout=20) as response:
        return response.read()


def get_repository_branch():

    metadata = json.loads(github_request(GITHUB_API_URL).decode("utf-8"))
    branch = metadata.get("default_branch")

    if not isinstance(branch, str) or not branch:
        raise ValueError("Branche par défaut GitHub introuvable.")

    return branch


def version_parts(version):

    match = re.match(r"^\s*[vV]?(\d+(?:\.\d+)*)", str(version))

    if not match:
        return ()

    parts = [int(part) for part in match.group(1).split(".")]

    while len(parts) < 3:
        parts.append(0)

    return tuple(parts)


def is_remote_version_newer(local_version, remote_version):

    local_parts = version_parts(local_version)
    remote_parts = version_parts(remote_version)

    return bool(local_parts and remote_parts and remote_parts > local_parts)


def get_remote_version():

    branch = get_repository_branch()

    try:
        remote = github_request(
            f"https://raw.githubusercontent.com/{UPDATER_REPOSITORY}/{branch}/version.txt"
        )
    except urllib.error.HTTPError:
        raise ValueError("Le fichier version.txt est absent sur le dépôt GitHub.")

    version = remote.decode("utf-8").strip()

    if not version_parts(version):
        raise ValueError("Le fichier version.txt distant est invalide.")

    return branch, version


def safe_extract_archive(archive_path, destination):

    with zipfile.ZipFile(archive_path) as archive:
        destination = destination.resolve()

        for member in archive.infolist():
            target = (destination / member.filename).resolve()

            if destination not in target.parents and target != destination:
                raise ValueError("Archive contenant un chemin invalide.")

        archive.extractall(destination)


def prepare_update_stage(update_dir, branch):

    archive_path = update_dir / "repository.zip"
    archive_path.write_bytes(github_request(
        f"https://api.github.com/repos/{UPDATER_REPOSITORY}/zipball/{branch}"
    ))

    extracted_dir = update_dir / "extracted"
    extracted_dir.mkdir()
    safe_extract_archive(archive_path, extracted_dir)

    repository_roots = [
        path for path in extracted_dir.iterdir()
        if path.is_dir()
    ]

    if len(repository_roots) == 1:
        source_dir = repository_roots[0]
    elif (extracted_dir / "main.py").exists():
        source_dir = extracted_dir
    else:
        raise ValueError("Structure de l'archive GitHub invalide.")

    stage_dir = update_dir / "stage"
    stage_dir.mkdir()
    protected_names = {
        "config.json",
        "mods_registry.json",
        "beamng_loader.log",
        "versions",
    }

    for source in source_dir.iterdir():
        if source.name in protected_names or source.name == ".git":
            continue

        destination = stage_dir / source.name

        if source.is_dir():
            shutil.copytree(source, destination)
        else:
            shutil.copy2(source, destination)

    if not (stage_dir / "main.py").exists():
        raise ValueError("L'archive distante ne contient pas main.py.")

    return stage_dir


def schedule_update(stage_dir):
    update_dir = stage_dir.parent
    launcher = BASE_DIR / "Lancer.bat"
    updater_script = update_dir / "apply_update.py"

    script = f"""import os
import shutil
import subprocess
import time

app = os.path.normpath({str(BASE_DIR)!r})
stage = os.path.normpath({str(stage_dir)!r})
parent_pid = {os.getpid()}

deadline = time.time() + 30
while time.time() < deadline:
    result = subprocess.run(
        ["tasklist", "/FI", "PID eq " + str(parent_pid), "/FO", "CSV", "/NH"],
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
    )
    running = ('","' + str(parent_pid) + '","') in result.stdout
    if not running:
        break
    time.sleep(0.5)

time.sleep(1)

for name in os.listdir(stage):
    source = os.path.join(stage, name)
    destination = os.path.join(app, name)
    if os.path.isdir(source):
        if os.path.exists(destination):
            shutil.rmtree(destination)
        shutil.copytree(source, destination)
    else:
        shutil.copy2(source, destination)

comspec = os.environ.get("COMSPEC", "cmd.exe")
subprocess.Popen(
    [comspec, "/d", "/c", "call", {str(launcher)!r}],
    cwd=app,
    creationflags=getattr(subprocess, "CREATE_NEW_CONSOLE", 0),
)
"""

    updater_script.write_text(script, encoding="utf-8")

    subprocess.Popen(
        [sys.executable, str(updater_script)],
        cwd=str(update_dir),
        creationflags=subprocess.DETACHED_PROCESS,
    )


def apply_available_update(branch, remote_version, silent=False):

    try:
        update_dir = Path(tempfile.mkdtemp(prefix="beamng_mod_loader_update_"))
        stage_dir = prepare_update_stage(update_dir, branch)
        schedule_update(stage_dir)

        print()
        success(
            f"Mise à jour {remote_version} préparée. "
            "Elle sera appliquée puis l'application redémarrera."
        )
        return True

    except (OSError, urllib.error.URLError, urllib.error.HTTPError, zipfile.BadZipFile,
            json.JSONDecodeError, ValueError) as exc:
        if not silent:
            error(f"Impossible de préparer la mise à jour : {exc}")
        log_error("Mise à jour automatique", exc)
        return False


def check_and_update(config, silent=False, manual=False):

    try:
        local_version = read_local_version()
        branch, remote_version = get_remote_version()

        if not is_remote_version_newer(local_version, remote_version):
            if not silent:
                success(
                    f"Application à jour (locale : {local_version}, "
                    f"dépôt : {remote_version})."
                )
            return False

        if not silent:
            print()
            warning(
                f"Nouvelle version disponible : {remote_version} "
                f"(actuelle : {local_version})."
            )

        if config.get("auto_update", True) or manual:
            return apply_available_update(branch, remote_version, silent=silent)

        if not silent:
            print("  Lancement depuis le menu [9] pour mettre à jour.")

        return False

    except (OSError, urllib.error.URLError, urllib.error.HTTPError,
            json.JSONDecodeError, ValueError) as exc:
        if not silent:
            error(f"Impossible de vérifier les mises à jour : {exc}")
        log_error("Vérification des mises à jour", exc)
        return False


# ============================================================
# REGISTRE DES MODS
# ============================================================

def load_registry():

    if not REGISTRY_FILE.exists():

        registry = {
            "mods": []
        }

        save_registry(registry)

        return registry

    try:

        with open(REGISTRY_FILE, "r", encoding="utf-8") as file:

            registry = json.load(file)

        if not isinstance(registry, dict) or not isinstance(registry.get("mods"), list):
            raise ValueError("Format de registre invalide.")

        registry.setdefault("mods", [])

        return registry

    except Exception as exc:

        log_error("Lecture du registre", exc)
        try:
            if REGISTRY_FILE.exists():
                backup = REGISTRY_FILE.with_name(
                    f"{REGISTRY_FILE.stem}.corrompu-{datetime.now().strftime('%Y%m%d-%H%M%S')}.json"
                )
                shutil.copy2(REGISTRY_FILE, backup)
                warning(f"Copie de sauvegarde créée : {backup.name}")
        except OSError:
            pass

        error("Impossible de lire le registre.")

        return {
            "mods": []
        }


def save_registry(registry):

    save_json(REGISTRY_FILE, registry)


def mods_dir(config):

    return Path(config["beamng_mods_dir"]).expanduser()


def normalize_path(path):

    return os.path.normcase(
        os.path.abspath(str(path))
    )


# ============================================================
# GESTION AUTOMATIQUE DES CACHES BEAMNG
# ============================================================

def beamng_profile_dir(config):

    value = config.get("beamng_profile_dir")

    if value:
        return Path(value).expanduser()

    documents = Path.home() / "Documents" / "BeamNG.drive"

    if documents.exists():
        return documents

    return documents


def beamng_cache_roots(config):

    roots = []

    profile = beamng_profile_dir(config)

    for relative in (
        "cache",
        "caches",
        "vehicles",
        "vehicle",
    ):
        candidate = profile / relative
        if candidate.exists():
            roots.append(candidate)

    local_appdata = Path(
        os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData" / "Local"))
    )

    beamng_appdata = local_appdata / "BeamNG.drive"

    if beamng_appdata.exists():
        roots.append(beamng_appdata)

    roaming_appdata = Path(
        os.environ.get("APPDATA", str(Path.home() / "AppData" / "Roaming"))
    )

    beamng_roaming = roaming_appdata / "BeamNG.drive"

    if beamng_roaming.exists():
        roots.append(beamng_roaming)

    unique = []

    for root in roots:
        normalized = normalize_path(root)

        if normalized not in {normalize_path(item) for item in unique}:
            unique.append(root)

    return unique


def mod_cache_identifiers(record):

    identifiers = set()

    def add(value):
        value = str(value or "").strip().lower()

        if len(value) >= 3:
            identifiers.add(value)
            identifiers.add(safe_name(value).replace("-", "_"))
            identifiers.add(safe_name(value).replace("-", ""))

    add(record.get("stable_key"))
    add(record.get("name"))

    brand = record.get("brand")

    if brand:
        add(f"{brand} {record.get('name', '')}")

    active_path = record.get("active_path")

    if active_path:
        add(Path(active_path).stem)

    for version in record.get("versions", []):

        archive = version.get("archive")

        if archive:
            add(Path(archive).stem)

    normalized = set()

    for value in identifiers:
        compact = re.sub(r"[^a-z0-9]+", "", value)

        if len(compact) >= 3:
            normalized.add(compact)

    return normalized


def cache_entry_matches(entry, identifiers):

    name = re.sub(
        r"[^a-z0-9]+",
        "",
        entry.name.lower()
    )

    if not name:
        return False

    for identifier in identifiers:
        if len(identifier) >= 3 and identifier in name:
            return True

    return False


def clean_mod_caches(config, record):

    if not config.get("auto_clean_caches", True):
        return 0

    identifiers = mod_cache_identifiers(record)

    if not identifiers:
        return 0

    removed = 0
    text_suffixes = {
        ".json",
        ".pc",
        ".cfg",
        ".txt",
        ".xml",
        ".ini",
        ".lua",
    }

    for root in beamng_cache_roots(config):

        if not root.exists():
            continue

        try:

            entries = list(root.rglob("*"))

        except Exception as exc:

            log_error(f"Parcours du cache {root}", exc)
            continue

        entries.sort(
            key=lambda item: len(item.parts),
            reverse=True
        )

        for entry in entries:

            if not entry.exists():
                continue

            if not cache_entry_matches(entry, identifiers):

                if (
                    entry.is_file()
                    and entry.suffix.lower() in text_suffixes
                    and entry.stat().st_size <= 2 * 1024 * 1024
                ):

                    try:

                        content = entry.read_text(
                            encoding="utf-8",
                            errors="ignore"
                        ).lower()

                        compact_content = re.sub(
                            r"[^a-z0-9]+",
                            "",
                            content
                        )

                        if any(
                            identifier in compact_content
                            for identifier in identifiers
                        ):
                            entry.unlink()
                            removed += 1

                    except (OSError, ValueError) as exc:

                        log_error(
                            f"Nettoyage du fichier cache {entry}",
                            exc
                        )

                continue

            try:

                if entry.is_dir():
                    shutil.rmtree(entry)
                else:
                    entry.unlink()

                removed += 1

            except (OSError, ValueError) as exc:

                log_error(
                    f"Nettoyage du cache {entry}",
                    exc
                )

    return removed


def clean_disabled_mod_caches(config, registry):

    if not config.get("auto_clean_caches", True):
        return 0

    removed = 0

    for record in registry.get("mods", []):

        active_path = record.get("active_path")

        if active_path:
            active = Path(active_path)

            if active.exists():
                continue

            disabled = Path(
                str(active) + ".disabled"
            )

            if disabled.exists():
                record["active_path"] = ""
                record["updated_at"] = now()
            else:
                record["active_path"] = ""
                record["updated_at"] = now()

        else:
            disabled = True

        if not active_path or disabled:
            removed += clean_mod_caches(config, record)

    return removed


def find_disabled_mod_path(config, record):

    disabled_path = record.get("disabled_path")

    if disabled_path:

        candidate = Path(disabled_path)

        if candidate.exists():
            return candidate

    active_path = record.get("active_path")

    if active_path:

        candidate = Path(str(active_path) + ".disabled")

        if candidate.exists():
            return candidate

    identifiers = mod_cache_identifiers(record)

    if not identifiers:
        return None

    root = mods_dir(config)

    if not root.exists():
        return None

    matches = []

    for candidate in root.rglob("*.zip.disabled"):

        if cache_entry_matches(candidate, identifiers):
            matches.append(candidate)

    if len(matches) == 1:
        return matches[0]

    return None


def reactivate_mod(config, registry, record):

    disabled = find_disabled_mod_path(config, record)

    if disabled is None:
        warning("Aucun fichier désactivé trouvé pour ce mod.")
        return False

    target = Path(str(disabled)[:-len(".disabled")])

    try:
        if target.exists():
            target.unlink()

        disabled.rename(target)
        record["active_path"] = str(target)
        record.pop("disabled_path", None)
        record["updated_at"] = now()
        save_registry(registry)

        success("Mod réactivé.")
        success(f"Fichier actif : {target}")
        return True

    except Exception as exc:
        log_error("Réactivation du mod", exc)
        error(str(exc))
        return False


# ============================================================
# OUTILS DE NOMMAGE
# ============================================================

def safe_name(value):

    value = str(value or "").strip().lower()

    value = re.sub(
        r"[^\w-]+",
        "-",
        value,
        flags=re.UNICODE
    )

    value = re.sub(r"-+", "-", value)

    return value.strip("-") or "inconnu"


def clean_vehicle_filename(brand, name, years):

    brand = safe_name(brand)
    name = safe_name(name)

    year_text = ""

    if isinstance(years, dict):

        minimum = years.get("min")
        maximum = years.get("max")

        if minimum and maximum:

            if str(minimum) == str(maximum):
                year_text = str(minimum)
            else:
                year_text = f"{minimum}-{maximum}"

        elif minimum:
            year_text = str(minimum)

        elif maximum:
            year_text = str(maximum)

    if not year_text and isinstance(years, dict):
        year_text = str(
            years.get("generation")
            or years.get("gen")
            or ""
        )

    safe_year = safe_name(year_text)
    suffix = (
        f"-{safe_year}"
        if safe_year and safe_year not in name
        else ""
    )

    return f"{brand}-{name}{suffix}.zip"


def vehicle_generation(years):

    if isinstance(years, dict):

        minimum = years.get("min")
        maximum = years.get("max")

        if minimum is None:
            minimum = years.get("start")

        if maximum is None:
            maximum = years.get("end")

        if minimum is not None or maximum is not None:

            if minimum is not None and maximum is not None:
                return f"{minimum}-{maximum}"

            if minimum is not None:
                return f"{minimum}-"

            return f"-{maximum}"

        for key in ("generation", "gen"):
            if years.get(key) is not None:
                return safe_name(years.get(key))

    if years is not None and str(years).strip():
        return safe_name(years)

    return "unknown"


def unique_archive_path(folder, filename):

    candidate = folder / filename

    if not candidate.exists():
        return candidate

    stem = Path(filename).stem
    suffix = Path(filename).suffix or ".zip"
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    candidate = folder / f"{stem}_{timestamp}{suffix}"
    counter = 2

    while candidate.exists():
        candidate = folder / f"{stem}_{timestamp}_{counter}{suffix}"
        counter += 1

    return candidate


# ============================================================
# IDENTITE MANUELLE DU VEHICULE
# ============================================================

UNKNOWN_VEHICLE_VALUES = {
    "",
    "inconnu",
    "inconnue",
    "unknown",
    "n/a",
    "na",
    "none",
    "null",
    "non renseigne",
    "non renseigné",
}


def is_unknown_vehicle_value(value):

    if value is None:
        return True

    normalized = str(value).strip().lower()
    normalized = normalized.replace("_", " ").replace("-", " ")
    normalized = " ".join(normalized.split())

    return normalized in UNKNOWN_VEHICLE_VALUES


def years_value_missing(years):

    if not isinstance(years, dict):
        return is_unknown_vehicle_value(years)

    if any(
        not is_unknown_vehicle_value(years.get(key))
        for key in ("generation", "gen", "min", "max", "start", "end")
    ):
        return False

    return True


def prompt_vehicle_identity(brand, name, years, archive_name):

    brand_missing = is_unknown_vehicle_value(brand)
    name_missing = is_unknown_vehicle_value(name)
    years_missing = years_value_missing(years)

    if not brand_missing and not name_missing and not years_missing:
        return brand, name, years

    print()
    answer = input(
        "  La marque, le modèle ou la génération/année n'a pas été détecté(e). "
        "Souhaitez-vous les préciser ? (o/n) : "
    ).strip().lower()

    if answer not in ("o", "oui", "y", "yes"):
        return (
            "inconnu" if brand_missing else brand,
            "inconnu" if name_missing else name,
            years,
        )

    if brand_missing:
        brand = input("  Marque : ").strip() or "inconnu"

    if name_missing:
        name = input("  Modèle : ").strip() or "inconnu"

    if years_missing:
        generation_or_year = input(
            "  Génération ou année : "
        ).strip()

        if generation_or_year:
            if generation_or_year.isdigit() and len(generation_or_year) == 4:
                years = {
                    "min": generation_or_year,
                    "max": generation_or_year,
                }
            else:
                years = {"generation": generation_or_year}

    return brand, name, years


KNOWN_VEHICLE_BRANDS = (
    "acura", "alfa romeo", "aston martin", "audi", "bmw", "bentley",
    "bugatti", "buick", "cadillac", "chevrolet", "chrysler", "citroen",
    "dacia", "dodge", "ferrari", "fiat", "ford", "gmc", "honda",
    "hyundai", "infiniti", "jaguar", "jeep", "kia", "lamborghini",
    "land rover", "lexus", "lotus", "mazda", "mercedes",
    "mercedes-benz", "mini", "mitsubishi", "nissan", "opel", "peugeot",
    "polestar", "porsche", "renault", "rolls royce", "seat", "skoda",
    "subaru", "tesla", "toyota", "volkswagen", "volvo",
)


def infer_vehicle_identity_from_filename(filename):

    text = re.sub(r"\.(zip|rar|7z)$", "", str(filename), flags=re.I)
    text = re.sub(r"[_-]?modland(?:\.net)?$", "", text, flags=re.I)
    text = re.sub(
        r"\bver(?:sion)?\.?\s*\d+(?:\.\d+)*(?:[^ ]*)$",
        "",
        text,
        flags=re.I,
    )
    text = re.sub(r"[_-]+", " ", text).strip()
    text = re.sub(r"\s+", " ", text)

    if not text:
        return "inconnu", "inconnu", {}

    lowered = text.lower()
    brand = "inconnu"
    remainder = text

    for known_brand in sorted(KNOWN_VEHICLE_BRANDS, key=len, reverse=True):
        if lowered == known_brand or lowered.startswith(known_brand + " "):
            brand = text[:len(known_brand)]
            remainder = text[len(known_brand):].strip(" -")
            break

    if brand == "inconnu":
        parts = text.split(" ", 1)
        brand = parts[0]
        remainder = parts[1] if len(parts) > 1 else "inconnu"

    generation = None
    match = re.search(r"\(([A-Za-z]*\d+[A-Za-z]*|\d{3,4})\)", remainder)
    if match:
        generation = match.group(1)
    else:
        match = re.search(
            r"\b([A-Za-z]{1,3}\d{2,4}[A-Za-z]?|\d{3,4})\b",
            remainder,
        )
        if match:
            generation = match.group(1)

    years = {"generation": generation} if generation else {}

    model = remainder.strip() or "inconnu"
    if generation:
        model = re.sub(
            rf"\(?{re.escape(generation)}\)?",
            "",
            model,
            count=1,
            flags=re.I,
        ).strip(" -")

        model_keywords = (
            "patch", "miroir", "mirror", "detail", "detaill",
            "detailed", "remaster", "fix",
        )
        if (
            model.lower() in ("", "e92")
            or any(
                keyword in model.lower()
                for keyword in model_keywords
            )
        ):
            model = "inconnu"

    if not model:
        model = "inconnu"

    return brand, model, years


# ============================================================
# ANALYSE DES ARCHIVES ZIP
# ============================================================

def read_vehicle_info(archive):

    with zipfile.ZipFile(archive, "r") as zip_file:

        for filename in zip_file.namelist():

            normalized = filename.replace("\\", "/")

            parts = normalized.split("/")

            if (
                len(parts) >= 3
                and parts[0].lower() == "vehicles"
                and parts[-1].lower() == "info.json"
            ):

                try:

                    content = zip_file.read(filename)

                    return json.loads(
                        content.decode("utf-8-sig")
                    )

                except Exception:

                    continue

    return None


def detect_archive(archive):

    archive = Path(archive)

    if not archive.exists():
        raise FileNotFoundError("Archive introuvable.")

    if not zipfile.is_zipfile(archive):
        raise ValueError("Le fichier n'est pas une archive ZIP valide.")

    with zipfile.ZipFile(archive, "r") as zip_file:

        entries = zip_file.infolist()
        names = [
            name.replace("\\", "/").lower()
            for name in zip_file.namelist()
        ]

    archive_size = archive.stat().st_size
    three_d_extensions = (
        ".dae", ".cdae", ".fbx", ".obj", ".3ds",
        ".gltf", ".glb", ".mesh",
    )
    three_d_names = [
        name for name in names
        if not name.endswith("/")
        and name.rsplit("/", 1)[-1].lower().endswith(
            three_d_extensions
        )
    ]
    has_three_d = bool(three_d_names)

    has_vehicle_structure = any(
        name.startswith("vehicles/")
        or "/vehicles/" in name
        or name.endswith(".jbeam")
        for name in names
    )
    has_map_structure = any(
        name.startswith("levels/")
        or "/levels/" in name
        for name in names
    )

    # --------------------------------------------------------
    # DETECTION VEHICULE
    # --------------------------------------------------------

    info = read_vehicle_info(archive)

    if info is not None:

        brand = info.get("Brand")
        name = info.get("Name")

        years = info.get("Years", {})

        if not isinstance(years, dict):
            years = {}

        brand, name, years = prompt_vehicle_identity(
            brand,
            name,
            years,
            archive.stem,
        )

        description = info.get("Description", "")

        filename = clean_vehicle_filename(
            brand,
            name,
            years
        )

        return {
            "type": "vehicle",
            "brand": str(brand),
            "name": str(name),
            "years": years,
            "description": str(description),
            "filename": filename,
            "stable_key": (
                f"vehicle:{safe_name(brand)}:"
                f"{safe_name(name)}:"
                f"{safe_name(vehicle_generation(years))}"
            )
        }

    # --------------------------------------------------------
    # DETECTION MAP
    # --------------------------------------------------------

    is_map = has_map_structure or (
        has_three_d
        and any(
            "/levels/" in name or name.startswith("levels/")
            for name in names
        )
    )

    if is_map:

        return {
            "type": "map",
            "brand": None,
            "name": archive.stem,
            "years": {},
            "description": "",
            "filename": archive.name,
            "stable_key": f"map:{safe_name(archive.stem)}",
            "archive_size": archive_size,
            "three_d_file_count": len(three_d_names),
        }

    # Les archives contenant des modèles 3D mais aucun info.json peuvent
    # encore être des véhicules (souvent avec uniquement des fichiers JBeam/Dae).
    if has_three_d or has_vehicle_structure:

        brand, name, years = infer_vehicle_identity_from_filename(
            archive.stem
        )

        brand, name, years = prompt_vehicle_identity(
            brand,
            name,
            years,
            archive.stem,
        )

        filename = clean_vehicle_filename(
            brand,
            name,
            years
        )

        return {
            "type": "vehicle",
            "brand": str(brand),
            "name": str(name),
            "years": years,
            "description": "",
            "filename": filename,
            "stable_key": (
                f"vehicle:{safe_name(brand)}:"
                f"{safe_name(name)}:"
                f"{safe_name(vehicle_generation(years))}"
            ),
            "archive_size": archive_size,
            "three_d_file_count": len(three_d_names),
        }

    # --------------------------------------------------------
    # AUTRES MODS
    # --------------------------------------------------------

    return {
        "type": "ui",
        "brand": None,
        "name": archive.stem,
        "years": {},
        "description": "",
        "filename": archive.name,
        "stable_key": f"ui:{safe_name(archive.stem)}",
        "archive_size": archive_size,
        "three_d_file_count": len(three_d_names),
    }


# ============================================================
# DOSSIERS DE DESTINATION
# ============================================================

def category_folder(config, meta):

    categories = config.get("categories", {})

    category = categories.get(
        meta["type"],
        "ui-pluging"
    )

    root = mods_dir(config)

    if meta["type"] == "vehicle":

        brand = safe_name(meta.get("brand", "inconnu"))

        return root / category / brand

    return root / category


def version_folder(meta):

    if meta["type"] == "vehicle":

        brand = safe_name(meta.get("brand", "inconnu"))

        return VERSIONS_DIR / "vehicules" / brand

    if meta["type"] == "map":

        return VERSIONS_DIR / "map"

    return VERSIONS_DIR / "ui-pluging"


# ============================================================
# REGISTRE : AJOUT / MISE A JOUR
# ============================================================

def find_record(registry, stable_key):

    for record in registry["mods"]:

        if record.get("stable_key") == stable_key:
            return record

    return None


def upsert_record(registry, meta, active_path, source):

    record = find_record(
        registry,
        meta["stable_key"]
    )

    if record is None:

        record = {
            "id": f"mod-{len(registry['mods']) + 1:04d}",
            "stable_key": meta["stable_key"],
            "type": meta["type"],
            "brand": meta.get("brand"),
            "name": meta["name"],
            "years": meta.get("years", {}),
            "description": meta.get("description", ""),
            "active_path": str(active_path),
            "created_at": now(),
            "updated_at": now(),
            "versions": []
        }

        registry["mods"].append(record)

    record["type"] = meta["type"]
    record["brand"] = meta.get("brand")
    record["name"] = meta["name"]
    record["years"] = meta.get("years", {})
    record["description"] = meta.get("description", "")
    record["active_path"] = str(active_path)
    record["updated_at"] = now()

    return record


def add_version(record, archive, label, added_at=None, note=""):

    normalized = normalize_path(archive)

    for version in record.get("versions", []):

        existing = version.get("archive")

        if existing and normalize_path(existing) == normalized:
            return False

    record.setdefault("versions", [])

    record["versions"].append({
        "label": label,
        "archive": str(archive),
        "added_at": added_at,
        "detected_at": now(),
        "note": note
    })

    return True


# ============================================================
# INSTALLATION D'UN MOD
# ============================================================

def install_archive(config, registry, archive, source="installation", note=""):

    archive = Path(archive).expanduser()

    if not archive.exists():
        raise FileNotFoundError("Fichier introuvable.")

    meta = detect_archive(archive)

    destination_folder = category_folder(config, meta)
    destination_folder.mkdir(parents=True, exist_ok=True)
    destination = destination_folder / meta["filename"]

    if normalize_path(archive) != normalize_path(destination) and destination.exists():
        destination = unique_archive_path(
            destination_folder,
            meta["filename"]
        )
        success("Un fichier portant ce nom existe déjà : nouvelle version créée.")

    if normalize_path(archive) != normalize_path(destination):
        shutil.copy2(archive, destination)

    history_folder = version_folder(meta)
    history_folder.mkdir(parents=True, exist_ok=True)

    history_archive = unique_archive_path(
        history_folder,
        (
            f"{Path(meta['filename']).stem}_"
            f"{datetime.now().strftime('%Y%m%d_%H%M%S')}.zip"
        )
    )

    if normalize_path(archive) != normalize_path(history_archive):
        shutil.copy2(archive, history_archive)

    record = upsert_record(
        registry,
        meta,
        destination,
        source
    )

    clean_mod_caches(config, record)

    add_version(
        record,
        history_archive,
        "installation",
        added_at=now(),
        note=note or "Installation via ARLU Mod Loader."
    )

    save_registry(registry)

    success("Mod installé.")
    if meta["type"] == "vehicle":
        success(f"Marque : {meta.get('brand') or 'Non détectée'}")
        success(f"Modèle : {meta.get('name') or 'Non détecté'}")
        success(
            "Génération/année : "
            f"{vehicle_generation_label(meta.get('years', {}))}"
        )
    else:
        success(f"Nom : {meta['name']}")
    success(f"Type : {meta['type']}")
    success(f"Destination : {destination}")

    return destination


def install_mod(config, registry):

    header("INSTALLER UN MOD")

    print("  Colle le chemin du fichier ZIP.")
    print("  Tu peux également glisser le ZIP dans la console.\n")

    try:
        raw_path = input("  Chemin : ").strip()
    except (EOFError, KeyboardInterrupt):
        warning("Installation annulée.")
        return
    raw_path = raw_path.strip('"').strip("'")

    if not raw_path:
        warning("Aucun chemin fourni.")
        return

    try:
        install_archive(
            config,
            registry,
            raw_path,
            source="installation_locale"
        )
    except Exception as exc:
        log_error("Installation du mod", exc)
        error(str(exc))


# ============================================================
# SCAN OPTIMISE DES MODS
# ============================================================

def scan_existing(config, registry):

    header("SCAN DES MODS")

    root = mods_dir(config)

    if not root.exists():

        error("Dossier BeamNG introuvable.")
        print(f"  {root}")
        return

    # --------------------------------------------------------
    # 1. LECTURE DU REGISTRE
    # --------------------------------------------------------

    print(color("  Lecture du registre...", C.CYAN))

    known_paths = set()

    for record in registry.get("mods", []):

        active_path = record.get("active_path")

        if active_path:

            known_paths.add(
                normalize_path(active_path)
            )

        for version in record.get("versions", []):

            archive = version.get("archive")

            if archive:

                known_paths.add(
                    normalize_path(archive)
                )

    success(
        f"{len(known_paths)} chemin(s) connu(s) dans le registre."
    )

    # --------------------------------------------------------
    # 2. INVENTAIRE DES ARCHIVES
    # --------------------------------------------------------

    print(color("\n  Inventaire des archives ZIP...", C.CYAN))

    archives = []

    try:

        archives = [
            path
            for path in root.rglob("*")
            if path.is_file()
            and path.suffix.lower() == ".zip"
            and not path.name.startswith(".")
        ]

    except Exception as exc:

        log_error("Inventaire des archives", exc)

        error("Impossible de parcourir le dossier des mods.")
        return

    if not archives:

        warning("Aucune archive ZIP trouvée.")
        return

    # --------------------------------------------------------
    # 3. COMPARAISON AVEC LE REGISTRE
    # --------------------------------------------------------

    missing = []

    for archive in archives:

        archive_path = normalize_path(archive)

        if archive_path not in known_paths:
            missing.append(archive)

    already_known = len(archives) - len(missing)

    print()

    success(f"{len(archives)} archive(s) trouvée(s).")
    success(f"{already_known} archive(s) déjà enregistrée(s).")

    if not missing:

        success("Registre déjà synchronisé.")
        return

    warning(
        f"{len(missing)} nouvelle(s) archive(s) à analyser."
    )

    # --------------------------------------------------------
    # 4. ANALYSE UNIQUEMENT DES ARCHIVES MANQUANTES
    # --------------------------------------------------------

    progress = Progress(
        len(missing),
        "ANALYSE DES NOUVEAUX MODS"
    )

    found = 0
    failed = 0

    for index, archive in enumerate(missing, 1):

        try:

            meta = detect_archive(archive)

            # Copie dans la bibliothèque historique.
            history_folder = version_folder(meta)

            history_folder.mkdir(
                parents=True,
                exist_ok=True
            )

            history_archive = unique_archive_path(
                history_folder,
                archive.name
            )

            shutil.copy2(
                archive,
                history_archive
            )

            record = upsert_record(
                registry,
                meta,
                archive,
                "scan_initial"
            )

            add_version(
                record,
                history_archive,
                "detecte-au-scan",
                added_at=None,
                note="Date d'installation initiale inconnue."
            )

            found += 1

        except Exception as exc:

            failed += 1

            log_error(
                f"Analyse de {archive.name}",
                exc
            )

        progress.update(
            index,
            archive.name
        )

    # --------------------------------------------------------
    # 5. SAUVEGARDE
    # --------------------------------------------------------

    save_registry(registry)

    progress.finish()

    print()

    success(f"{found} nouveau(x) mod(s) enregistré(s).")

    if failed:

        warning(
            f"{failed} archive(s) en erreur. Voir les logs."
        )

    print()

    success("Synchronisation terminée.")


# ============================================================
# BIBLIOTHEQUE DES MODS
# ============================================================

def show_library(registry):

    header("BIBLIOTHEQUE DES MODS")

    mods = registry.get("mods", [])

    if not mods:
        warning("Aucun mod enregistré.")
        return

    def format_size(path):
        try:
            return format_bytes(Path(path).stat().st_size)
        except (OSError, ValueError):
            return "Inconnue"

    for index, record in enumerate(mods, 1):

        name = record.get("name", "Sans nom")
        brand = record.get("brand")
        mod_type = record.get("type", "inconnu")

        if brand:
            display_name = f"{brand} {name}"
        else:
            display_name = name

        versions = record.get("versions", [])
        active_path = record.get("active_path", "")

        print(
            color(f"  [{index}] ", C.CYAN)
            + color(display_name, C.WHITE + C.BOLD)
        )

        if len(versions) > 1:

            for version_index, version in enumerate(versions, 1):

                label = version.get("label") or f"Version {version_index}"
                archive = version.get("archive", "")

                is_active = (
                    bool(active_path)
                    and bool(archive)
                    and normalize_path(active_path) == normalize_path(archive)
                )

                print(color(f"      --- {label} ---", C.CYAN))
                print(f"      Taille : {format_size(archive)}")

                if is_active:
                    print(color("      Statut : Activé", C.GREEN))
                else:
                    print(color("      Statut : Désactivé", C.DIM))

        else:

            if active_path:
                size = format_size(active_path)
            elif versions:
                size = format_size(versions[0].get("archive", ""))
            else:
                size = "Inconnue"

            is_active = bool(active_path) and Path(active_path).exists()

            print(f"      Taille : {size}")

            if is_active:
                print(color("      Statut : Activé", C.GREEN))
            else:
                print(color("      Statut : Désactivé", C.DIM))

        print(f"      Type : {mod_type}")
        print()

    print(color(f"  Total : {len(mods)} mod(s)", C.CYAN))


# ============================================================
# CHANGEMENT DE VERSION
# ============================================================

def manage_mod(config, registry):

    header("DESACTIVER OU SUPPRIMER UN MOD")

    mods = registry.get("mods", [])

    if not mods:
        warning("Aucun mod enregistré.")
        return

    for index, record in enumerate(mods, 1):
        active_path = record.get("active_path", "")
        status = "Activé" if active_path and Path(active_path).exists() else "Désactivé"

        print(
            f"  [{index}] {record.get('name', 'Sans nom')} "
            f"- {status}"
        )

    print()
    selection = prompt_choice("  Numéro du mod", 1, len(mods))

    record = mods[selection - 1]
    active_path = record.get("active_path", "")
    is_active = bool(active_path) and Path(active_path).exists()

    print()
    if is_active:
        print("  [1] Désactiver")
        print("  [2] Supprimer")
    else:
        print("  [1] Réactiver")
        print("  [2] Désactiver")
        print("  [3] Supprimer")

    action = input("  Action : ").strip()

    allowed_actions = {"1", "2", "3"} if not is_active else {"1", "2"}

    if action not in allowed_actions:
        error("Sélection invalide.")
        return

    if action == "1":
        if not is_active:
            reactivate_mod(config, registry, record)
            return

        if not active_path:
            warning("Ce mod est déjà désactivé.")
            clean_mod_caches(config, record)
            return

        source = Path(active_path)
        disabled = Path(str(source) + ".disabled")

        try:
            if source.exists():
                if disabled.exists():
                    disabled.unlink()

                source.rename(disabled)

            record["active_path"] = ""
            record["disabled_path"] = str(disabled)
            record["updated_at"] = now()
            save_registry(registry)

            removed = clean_mod_caches(config, record)
            success("Mod désactivé.")

            if removed:
                success(f"{removed} élément(s) obsolète(s) retiré(s) du cache.")

        except Exception as exc:
            log_error("Désactivation du mod", exc)
            error(str(exc))

        return

    if not is_active and action == "2":
        warning("Ce mod est déjà désactivé.")
        clean_mod_caches(config, record)
        return

    if not is_active:
        action = "3"

    confirmation = input(
        "  Confirmer la suppression définitive ? (o/n) : "
    ).lower().strip()

    if confirmation != "o":
        warning("Suppression annulée.")
        return

    try:
        paths = set()

        if active_path:
            paths.add(Path(active_path))

        for version in record.get("versions", []):
            archive = version.get("archive")

            if archive:
                paths.add(Path(archive))

        for path in paths:
            if not path.exists():
                continue

            if normalize_path(path).startswith(normalize_path(VERSIONS_DIR)):
                path.unlink()
            elif path.suffix.lower() == ".zip":
                path.unlink()

            disabled = Path(str(path) + ".disabled")

            if disabled.exists():
                disabled.unlink()

        mods.remove(record)
        save_registry(registry)

        removed = clean_mod_caches(config, record)
        success("Mod supprimé.")

        if removed:
            success(f"{removed} élément(s) obsolète(s) retiré(s) du cache.")

    except Exception as exc:
        log_error("Suppression du mod", exc)
        error(str(exc))


def switch_version(config, registry):

    header("CHANGER UNE VERSION")

    mods = registry.get("mods", [])

    if not mods:

        warning("Aucun mod enregistré.")
        return

    for index, record in enumerate(mods, 1):

        print(
            f"  [{index}] {record.get('name', 'Sans nom')}"
        )

    print()
    selection = prompt_choice("  Numéro du mod", 1, len(mods))

    record = mods[selection - 1]

    versions = record.get("versions", [])

    if not versions:

        warning("Aucune version disponible.")
        return

    print()

    for index, version in enumerate(versions, 1):

        label = version.get("label", "Version")

        print(
            f"  [{index}] {label}"
        )

        print(
            f"      Archive : {version.get('archive', '')}"
        )

    print()

    try:

        version_selection = int(
            input("  Numéro de la version : ")
        )

        if version_selection < 1 or version_selection > len(versions):
            raise ValueError

    except ValueError:

        error("Sélection invalide.")
        return

    selected = versions[version_selection - 1]

    source = Path(selected.get("archive", ""))

    if not source.exists():

        error("Archive historique introuvable.")
        return

    try:

        meta = detect_archive(source)

        destination_folder = category_folder(
            config,
            meta
        )

        destination_folder.mkdir(
            parents=True,
            exist_ok=True
        )

        destination = destination_folder / meta["filename"]

        if source.resolve() != destination.resolve():

            disabled_destination = Path(str(destination) + ".disabled")

            if disabled_destination.exists():
                disabled_destination.unlink()

            shutil.copy2(
                source,
                destination
            )

        record["active_path"] = str(destination)
        record.pop("disabled_path", None)
        record["updated_at"] = now()

        clean_mod_caches(config, record)
        save_registry(registry)

        success("Version activée.")
        success(f"Fichier actif : {destination}")

    except Exception as exc:

        log_error("Changement de version", exc)

        error(str(exc))


# ============================================================
# CONSULTATION DES LOGS
# ============================================================

def show_logs():

    header("JOURNAL DES EVENEMENTS")

    if not LOG_FILE.exists():

        warning("Aucun journal disponible.")
        return

    try:

        with open(
            LOG_FILE,
            "r",
            encoding="utf-8"
        ) as file:

            lines = file.readlines()

        if not lines:

            warning("Le journal est vide.")
            return

        print()

        for line in lines[-40:]:

            line = line.rstrip()

            if "ERROR" in line:

                print(color("  " + line, C.RED))

            elif "WARNING" in line:

                print(color("  " + line, C.YELLOW))

            else:

                print("  " + line)

        print()

        print(
            color(
                f"  {len(lines)} ligne(s) dans le journal.",
                C.CYAN
            )
        )

    except Exception as exc:

        error("Impossible de lire le journal.")
        log_error("Lecture des logs", exc)


# ============================================================
# MENU PRINCIPAL
# ============================================================

def launch_beamng():

    header("LANCEMENT DE BEAMNG")

    print(color("  Demande de lancement envoyée à Steam...", C.CYAN))
    print()

    try:

        launched = webbrowser.open(
            "steam://run/284160",
            new=0
        )

        if launched:
            success("BeamNG.drive a été transmis à Steam.")
        else:
            warning("Impossible d'ouvrir Steam automatiquement.")
            print("  Vérifie que Steam est installé.")

    except Exception as exc:

        log_error("Lancement de BeamNG via Steam", exc)
        error("Impossible de lancer BeamNG.drive.")
        print(f"  Détail : {exc}")


def close_beamng():

    if os.name != "nt":
        warning("La fermeture automatique est disponible uniquement sous Windows.")
        return

    try:

        class PROCESSENTRY32W(ctypes.Structure):
            _fields_ = [
                ("dwSize", ctypes.c_ulong),
                ("cntUsage", ctypes.c_ulong),
                ("th32ProcessID", ctypes.c_ulong),
                ("th32DefaultHeapID", ctypes.POINTER(ctypes.c_ulong)),
                ("th32ModuleID", ctypes.c_ulong),
                ("cntThreads", ctypes.c_ulong),
                ("th32ParentProcessID", ctypes.c_ulong),
                ("pcPriClassBase", ctypes.c_long),
                ("dwFlags", ctypes.c_ulong),
                ("szExeFile", ctypes.c_wchar * 260)
            ]

        kernel32 = ctypes.windll.kernel32
        user32 = ctypes.windll.user32

        kernel32.CreateToolhelp32Snapshot.argtypes = [
            ctypes.c_ulong,
            ctypes.c_ulong
        ]
        kernel32.CreateToolhelp32Snapshot.restype = ctypes.c_void_p

        kernel32.Process32FirstW.argtypes = [
            ctypes.c_void_p,
            ctypes.POINTER(PROCESSENTRY32W)
        ]
        kernel32.Process32FirstW.restype = ctypes.c_bool

        kernel32.Process32NextW.argtypes = [
            ctypes.c_void_p,
            ctypes.POINTER(PROCESSENTRY32W)
        ]
        kernel32.Process32NextW.restype = ctypes.c_bool

        kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
        kernel32.CloseHandle.restype = ctypes.c_bool

        user32.GetWindowThreadProcessId.argtypes = [
            ctypes.c_void_p,
            ctypes.POINTER(ctypes.c_ulong)
        ]
        user32.GetWindowThreadProcessId.restype = ctypes.c_ulong

        user32.SendMessageTimeoutW.argtypes = [
            ctypes.c_void_p,
            ctypes.c_uint,
            ctypes.c_size_t,
            ctypes.c_ssize_t,
            ctypes.c_uint,
            ctypes.c_uint,
            ctypes.POINTER(ctypes.c_size_t)
        ]
        user32.SendMessageTimeoutW.restype = ctypes.c_size_t

        enum_callback_type = ctypes.WINFUNCTYPE(
            ctypes.c_bool,
            ctypes.c_void_p,
            ctypes.c_void_p
        )
        user32.EnumWindows.argtypes = [
            enum_callback_type,
            ctypes.c_void_p
        ]
        user32.EnumWindows.restype = ctypes.c_bool

        snapshot = ctypes.windll.kernel32.CreateToolhelp32Snapshot(
            0x00000002,
            0
        )

        if snapshot == ctypes.c_void_p(-1).value:
            raise ctypes.WinError()

        process_ids = set()
        process = PROCESSENTRY32W()
        process.dwSize = ctypes.sizeof(PROCESSENTRY32W)

        first = ctypes.windll.kernel32.Process32FirstW(
            snapshot,
            ctypes.byref(process)
        )

        while first:

            if process.szExeFile.lower() == "beamng.drive.exe":
                process_ids.add(process.th32ProcessID)

            first = ctypes.windll.kernel32.Process32NextW(
                snapshot,
                ctypes.byref(process)
            )

        ctypes.windll.kernel32.CloseHandle(snapshot)

        if not process_ids:
            print("BeamNG.drive n'est pas en cours d'exécution.")
            return

        answer = input(
            "  Fermer BeamNG.drive ? (o/n) : "
        ).lower().strip()

        if answer != "o":
            return

        WM_CLOSE = 0x0010
        SMTO_ABORTIFHUNG = 0x0002

        closed_window = False

        def enum_callback(hwnd, _lparam):

            nonlocal closed_window

            process_id = ctypes.c_ulong()

            ctypes.windll.user32.GetWindowThreadProcessId(
                hwnd,
                ctypes.byref(process_id)
            )

            if process_id.value in process_ids:

                result = ctypes.c_size_t()

                sent = ctypes.windll.user32.SendMessageTimeoutW(
                    hwnd,
                    WM_CLOSE,
                    0,
                    0,
                    SMTO_ABORTIFHUNG,
                    1000,
                    ctypes.byref(result)
                )

                if sent:
                    closed_window = True

            return True

        callback = enum_callback_type(enum_callback)

        user32.EnumWindows(callback, 0)

        if closed_window:
            success("Demande de fermeture envoyée proprement à BeamNG.drive.")
        else:
            error("Impossible d'envoyer la demande de fermeture à BeamNG.drive.")

    except Exception as exc:

        log_error("Fermeture propre de BeamNG.drive", exc)
        error("Impossible de fermer BeamNG.drive.")
        print(f"  Détail : {exc}")


def main():

    enable_ansi()

    config = load_config()

    if config.get("auto_update", True):
        if check_and_update(config, silent=True):
            return

    registry = load_registry()

    removed_cache_entries = clean_disabled_mod_caches(config, registry)

    if removed_cache_entries:
        save_registry(registry)

    while True:

        header("MENU PRINCIPAL")

        active_count = sum(
            1
            for record in registry.get("mods", [])
            if record.get("active_path")
            and Path(record["active_path"]).exists()
        )
        mods_dir_ready = mods_dir(config).exists()

        print(color("  ÉTAT", C.BOLD))
        print(
            f"  Mods enregistrés : {len(registry.get('mods', []))}"
            f"  |  Actifs : {active_count}"
        )
        print(
            "  Dossier BeamNG : "
            + ("disponible" if mods_dir_ready else "introuvable")
        )
        print()

        print(color("  INSTALLATION", C.BOLD))
        print(color("  [1] ", C.CYAN) + "Installer une archive ZIP")
        print(color("  [2] ", C.CYAN) + "Scanner les mods déjà installés")

        print()
        print(color("  BIBLIOTHÈQUE", C.BOLD))
        print(color("  [3] ", C.CYAN) + "Voir tous les mods")
        print(color("  [4] ", C.CYAN) + "Changer une version")
        print(color("  [5] ", C.CYAN) + "Désactiver ou supprimer")

        print()
        print(color("  BEAMNG DRIVE", C.BOLD))
        print(color("  [6] ", C.CYAN) + "Lancer via Steam")
        print(color("  [7] ", C.CYAN) + "Fermer proprement")

        print()
        print(color("  OUTILS", C.BOLD))
        print(color("  [8] ", C.CYAN) + "Consulter le journal")
        print(color("  [9] ", C.CYAN) + "Vérifier une mise à jour")
        print()
        print(color("  [0] ", C.RED) + "Quitter")
        print()

        choice = prompt_choice("  Choix", 0, 9)

        actions = {
            1: lambda: install_mod(config, registry),
            2: lambda: scan_existing(config, registry),
            3: lambda: show_library(registry),
            4: lambda: switch_version(config, registry),
            5: lambda: manage_mod(config, registry),
            6: launch_beamng,
            7: close_beamng,
            8: show_logs,
            9: lambda: check_and_update(config, silent=False, manual=True),
        }

        if choice == 0:
            clear()

            print()
            print(color(
                "  Imaginez, développer, entretenu et publié par ARLU",
                C.CYAN + C.BOLD
            ))

            print()
            break

        try:
            actions[choice]()
        except KeyboardInterrupt:
            print()
            warning("Action interrompue.")
        except Exception as exc:
            log_error(f"Action du menu {choice}", exc)
            error(f"L'action a échoué : {exc}")
        finally:
            if choice != 0:
                pause()


# ============================================================
# DEMARRAGE
# ============================================================

if __name__ == "__main__":

    try:

        main()

    except KeyboardInterrupt:

        print()

        warning("Arrêt demandé par l'utilisateur.")

    except Exception as exc:

        log_error("Erreur générale", exc)

        error(f"Erreur inattendue : {exc}")

        pause()
