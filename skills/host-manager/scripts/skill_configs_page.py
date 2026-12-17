#!/usr/bin/env python3
"""Generate the self-contained HTML behind the skill configs dashboard page.

The overview tab is one table with every openbot-skills repo skill plus every
installed skill that is not OpenBot-managed. Managed skills come from the
.openbot-managed.json marker or the .openbot/skills-lock.json curated entries
(openbot-curated-skill-*), and curated packs such as pstack group their
companion skill folders into one row in the separate top tab.
Opening a skill from the overview shows its live config and its own
state/temp folders together. Secret-like values are masked before anything is
printed, and environment variable values are never read: only names stored
in config.

    python3 scripts/skill_configs_page.py                # HTML for the page
    python3 scripts/skill_configs_page.py --fingerprint  # content fingerprint
    python3 scripts/skill_configs_page.py --all          # title, HTML, fingerprint
    python3 scripts/skill_configs_page.py --json         # inventory as JSON

No network, no model, no writes.
"""

import hashlib
import html
import json
import os
import pathlib
import re
import sys
from datetime import datetime
from zoneinfo import ZoneInfo

HERE = pathlib.Path(__file__).resolve().parent
SKILL_DIR = HERE.parent
TIMEZONE = ZoneInfo("Europe/Istanbul")
MONTHS_TR = ("Oca", "Şub", "Mar", "Nis", "May", "Haz",
             "Tem", "Ağu", "Eyl", "Eki", "Kas", "Ara")
PAGE_TITLE = "Skill config'leri"
PAGE_ICON = "workflow"
TEMPLATE_VERSION = "v1"
GATE_STATE_NAME = "skill-configs-dashboard-gate.json"
MARKER = re.compile(
    r"<!-- skill-configs-dashboard v1 fingerprint=([0-9a-f]{16}) -->"
)
SCAN_STAMP = re.compile(r"Son tarama: <strong>[^<]*</strong>")

# Keys whose values are secret material. Keys ending in `_from_keys` hold the
# names of environment variables or headers, never the secret itself.
SECRET_WORDS = ("secret", "token", "password", "passwd", "credential",
                "cookie", "private", "api_key", "apikey", "access_key",
                "auth_key")
SECRET_EXACT = {"key", "auth", "authorization"}
SAFE_KEYS = {"headers_from_keys", "env_from_keys", "secrets_from_keys"}

# Skills that keep their config outside the shared openbot-config folder.
LEGACY_CONFIGS = {
    "ela-comfy": ("config.local.json", "ela-comfy/config.json"),
}

# One-line Turkish description of what each configured skill does, shown in
# the overview table. Slugs missing here fall back to a neutral placeholder.
SKILL_PURPOSES = {
    "agent-manager": "Ajan ekibini yönetir: yeni ajan kurar; profil, rutin ve notları denetler.",
    "api-skill-builder": "Bir API'yi veya tekrar eden iş akışını test edilmiş yerel bir OpenBot skill'ine dönüştürür.",
    "cloudflare-worker-site-releases": "Cloudflare Worker üzerindeki site veya oyun hub'ını sürüm, changelog ve git etiketiyle yayınlar; geri almayı tek komuta indirir.",
    "comfyui-server-access": "ComfyUI sunucusuna ham API erişimi: sağlık, iş gönderme, kuyruk ve dosya aktarımı.",
    "dokploy-panel-access": "Dokploy paneline API erişimi kurar; panel adresini ve kasalı anahtarı kullanarak uç noktaları çağırır.",
    "dokploy-postgres-setup": "Dokploy panelinde uzak Postgres ve yanına uygulamasını kurar; güvenli bağlantı yolunu seçer.",
    "ela-comfy": "Görsel üretimi için ComfyUI iş akışları, karakter promptları ve kuyruk yönetimi.",
    "hindsight-memory": "Ajanın uzun süreli anılarını atanmış Hindsight bankasında tutar: recall, kayıt ve eski bilgi düzeltmesi.",
    "hindsight-setup": "Bir OpenBot host'unu ve seçili ajanları Hindsight'a bağlar; sunucuyu doğrular, bankaları kurar ve recall'u kanıtlar.",
    "hindsight-value-check": "Hindsight bellek kalitesini, maliyetini ve eski bilgileri deterministik bir raporla denetler.",
    "host-manager": "Host'u bildirilen duruma getirir, doğrular, farkı uygular ve hosts reposuna kaydeder.",
    "openbot-data": "Yapılandırılmış bilgiyi tüm OpenBot ajanlarının okuyup yazdığı paylaşılan veritabanında tutar.",
    "openbot-host-on-dokploy": "Dokploy üzerinde OpenBot host'u kurar, yayınlar ve hesaba tek seferlik bağlar.",
    "openbot-site-hosting": "OpenBot üzerinde barındırılan küçük statik siteleri yayınlar, değiştirir, listeler ve siler.",
    "openbot-skill-creator": "Tekrarlanan bir iş akışını yerel OpenBot skill'i olarak kaydetmek için yeni skill oluşturur veya mevcut skill'i düzenler.",
    "portable-skill-repo-porting": "Yerel skill'leri host'a özel bilgilerden arındırıp her makinede kurulabilen tek bir herkese açık repoya taşır.",
    "product-brief": "Belirsiz bir isteği, kimse kod yazmadan önce tek sayfalık hedef, kapsam ve bitti ölçütlerine dönüştürür.",
    "publish-identity-gate": "Bir projeyi listelemeden, etiketlemeden veya yayınlamadan önce ne olduğunu kanıtlar; yanlış etiketin kalıcı olmasını önler.",
    "pstack": "poteto'nun pstack ajan iş akışları: 58 playbook ve prensip skill'ini pstack-* olarak kuran OpenBot managed paketi.",
    "repo-bootstrap": "Yeni özel repo ve TypeScript monorepo kurar; mevcut repoları ölçüp bakım panosunu günceller.",
    "skill-deprecation-handoff": "Yerine yenisi gelen bir skill'i, canlı bağlantıları bozmadan ve eski iz bırakmadan emekliye ayırır.",
    "uninstall-managed-skill": "openbot-config/skills/ altındaki sahiplik kayıtlarını okur; kuru çalıştırma sonrası tek bir yönetilen skill klasörünü kaldırır.",
}

# Short Turkish explanation of each setting for the config tables. Keys are the
# flattened dotted names shown in the table; dynamic names and list indices are
# covered by SETTING_PATTERNS below.
SETTING_NOTES = {
    "agent-manager": {
        "agents_root": "Ajan çalışma alanlarının kök klasörü.",
        "directives_path": "Ortak host direktifleri dosyasının yolu.",
        "role_heading": "AGENTS.md içinde ajana özel rol bölümünü başlatan başlık.",
        "agent_prefix": "Ajan klasör adlarının öneki.",
        "notes_template": "Not denetiminde kullanılacak özel şablon (boş: skill'in kendi şablonu).",
        "host_record": "Bu makinenin host.json kaydının yolu; OpenBot veri klasörü oradan okunur.",
        "chat_db_path": "Sohbet kayıtlarının tutulduğu OpenBot SQLite dosyası.",
        "chat_agents_table": "Sohbet DB'sindeki ajan kayıtları tablosu.",
        "chat_threads_table": "Sohbet DB'sindeki sohbet thread'leri tablosu.",
        "chat_messages_table": "Sohbet DB'sindeki mesajlar tablosu.",
        "chat_routines_table": "Sohbet DB'sindeki rutinler tablosu.",
        "chat_routine_triggers_table": "Sohbet DB'sindeki rutin tetikleyicileri tablosu.",
        "chat_routine_webhooks_table": "Sohbet DB'sindeki rutin webhook'ları tablosu.",
    },
    "comfyui-server-access": {
        "default_target": "Hedef belirtilmediğinde kullanılan ComfyUI hedefi.",
        "http_timeout": "HTTP isteklerinin zaman aşımı (saniye).",
        "run_timeout": "Bir iş akışının çalışma zaman aşımı (saniye).",
        "out_dir": "İndirilen çıktıların klasörü (boş: skill varsayılanı).",
    },
    "dokploy-panel-access": {
        "panel_url": "Dokploy panelinin adresi.",
    },
    "ela-comfy": {
        "default_target": "Hedef belirtilmediğinde kullanılan ComfyUI hedefi.",
        "defaults.out_dir": "Çıktıların kaydedileceği varsayılan klasör.",
        "defaults.http_timeout": "HTTP isteklerinin varsayılan zaman aşımı (saniye).",
        "defaults.run_timeout": "İş akışı çalışmasının varsayılan zaman aşımı (saniye).",
    },
    "host-manager": {
        "paths.agents_root": "Ajan çalışma alanlarının kök klasörü.",
        "paths.shared_root": "Paylaşılan dosyaların kök klasörü.",
        "paths.openbot_config": "Bu makinedeki OpenBot veri klasörü (openbot.db, pano sayfaları, avatarlar).",
        "accounts": "Host'un beklediği hesap tanımları (boş: tanımlı hesap yok).",
        "checks_disabled": "Doğrulamadan çıkarılan kontroller (boş: hiçbiri atlanmıyor).",
        "state_version": "Host'un kabul ettiği son standart sürümü; hm apply günceller.",
        "directives_path": "Sahibin ortak direktifler dosyasının yolu.",
        "header_note": "AGENTS.md başlığının altına yazılan hatırlatma satırı.",
        "role_heading": "AGENTS.md içinde ajana özel rol bölümünü başlatan başlık.",
        "agent_prefix": "Ajan çalışma klasörlerini tanımlayan önek.",
        "chat_db_path": "Sohbet deposunun yolu (boş: OpenBot varsayılanı).",
        "dashboard_timezone": "Dashboard tarih ve grafiklerinde kullanılan saat dilimi.",
        "dashboard_runs": "Dashboard'un gösterdiği son koşu sayısı (1-60).",
        "runtime": "Çalıştırma biçimi: docker veya native (boş: işletim sistemi varsayılanı).",
        "host_name": "Host'un hosts deposuna kaydolduğu ad (boş: henüz kayıtlı değil).",
        "hosts_repo": "Hosts deposu klonunun yerel yolu.",
        "hosts_remote": "Klon yoksa açılacağı uzak Git adresi.",
    },
    "openbot-host-on-dokploy": {
        "panel_url": "Dokploy panelinin adresi.",
        "project": "Host servislerinin açılacağı Dokploy projesi.",
        "environment": "Proje içindeki ortam (boş: panelin varsayılan ortamı).",
        "provider": "Kullanılacak GitHub sağlayıcısı (boş: panelin ilk sağlayıcısı).",
        "service_name": "Dokploy'da oluşturulacak servis adı.",
        "container_work_dir": "Konteyner içinde OpenBot verisinin tutulduğu klasör.",
        "template.owner": "Şablon reposunun GitHub sahibi.",
        "template.repository": "Docker şablon reposunun adı.",
        "template.branch": "Şablonun okunacağı Git dalı.",
        "template.compose_type": "Compose türü (örn. docker-compose).",
    },
}

# Explanations for settings whose names contain a target name or list index.
SETTING_PATTERNS = [
    (re.compile(r"^targets\.[^.]+\.url$"), "ComfyUI sunucusunun adresi."),
    (re.compile(r"^targets\.[^.]+\.note$"), "Hedefi tanımlayan kısa not."),
    (re.compile(r"^targets\.[^.]+\.headers_from_keys\..+$"),
     "Bu HTTP başlığına değer olarak konulacak ortam değişkeninin adı."),
    (re.compile(r"^repos\[\d+\]\.id$"), "Repo kaydının kısa kimliği."),
    (re.compile(r"^repos\[\d+\]\.path$"), "Repo klonunun yerel yolu (değişkenli şablon)."),
    (re.compile(r"^repos\[\d+\]\.remote$"), "Repo'nun uzak Git adresi."),
    (re.compile(r"^repos\[\d+\]\.scope$"),
     "Kopya düzeni; agent: her ajanda değil, bir ajan çalışma alanında klon yeter."),
    (re.compile(r"^accounts\[\d+\]\.id$"), "Hesap kaydının kısa kimliği."),
    (re.compile(r"^accounts\[\d+\]\.match$"),
     "Vault'taki girişle eşleşecek metin parçası; gizli değer okunmaz."),
    (re.compile(r"^accounts\[\d+\]\.lane$"), "Hesabın ait olduğu kulvar (örn. owner)."),
    (re.compile(r"^checks_disabled\[\d+\]\.id$"), "Atlanacak kontrolün kimliği."),
    (re.compile(r"^checks_disabled\[\d+\]\.reason$"), "Kontrolün neden atlandığı."),
]


def setting_note(slug, key):
    note = SETTING_NOTES.get(slug, {}).get(key)
    if note:
        return note
    for pattern, text in SETTING_PATTERNS:
        if pattern.match(key):
            return text
    return ""


def workspace_dir():
    """The agent workspace that holds this installed copy, when it sits in one."""
    for parent in (SKILL_DIR, *SKILL_DIR.parents):
        if (parent / ".agents").is_dir() or (parent / ".claude").is_dir():
            return parent
    return None


def openbot_root():
    """The OpenBot root holding Agents and Shared on this host, from config or layout."""
    openbot_home = os.environ.get("OPENBOT_HOME")
    if openbot_home:
        candidate = pathlib.Path(openbot_home).expanduser()
        if (candidate / "Agents").is_dir() and (candidate / "Shared").is_dir():
            return candidate
    shared = os.environ.get("OPENBOT_SHARED_DIR")
    if shared:
        candidate = pathlib.Path(shared).expanduser()
        if candidate.name == "Shared" and (candidate.parent / "Agents").is_dir():
            return candidate.parent
    for start in (SKILL_DIR, pathlib.Path.cwd()):
        for folder in (start, *start.parents):
            if (folder / "Agents").is_dir() and (folder / "Shared").is_dir():
                return folder
    home = pathlib.Path.home() / "OpenBot"
    if (home / "Agents").is_dir() and (home / "Shared").is_dir():
        return home
    raise SystemExit("no OpenBot root found with Agents and Shared folders")


def stamp(path):
    moment = datetime.fromtimestamp(path.stat().st_mtime, TIMEZONE)
    return f"{moment.day} {MONTHS_TR[moment.month - 1]} {moment.year} {moment:%H:%M}"


def now_stamp():
    moment = datetime.now(TIMEZONE)
    return f"{moment.day} {MONTHS_TR[moment.month - 1]} {moment.year} {moment:%H:%M}"


def installed_skills(root):
    """Slug -> sorted list of agent folder names that have it installed."""
    owners = {}
    agents = root / "Agents"
    for agent in sorted(agents.glob("agent-*"), key=lambda p: p.name):
        seen = set()
        for harness in (".agents", ".claude"):
            sk = agent / harness / "skills"
            if not sk.is_dir():
                continue
            for d in sk.iterdir():
                if (d / "SKILL.md").is_file():
                    seen.add(d.name)
        for slug in seen:
            owners.setdefault(slug, []).append(agent.name)
    return owners


def openbot_managed_skills(root):
    """Map managed slugs to metadata about why OpenBot owns them.

    Two authoritative sources count as OpenBot-managed:
    - skills carrying the .openbot-managed.json marker with managedBy=openbot;
    - curated OpenBot skills recorded in any agent's .openbot/skills-lock.json
      with an openbot-curated-skill-* id. A curated pack lists its companion
      skill folders under files as skills/<slug>/SKILL.md; those installed
      members are grouped under the pack slug.
    """
    managed = {}
    agents = root / "Agents"
    if not agents.is_dir():
        return managed
    installed = set()
    for agent in agents.glob("agent-*"):
        for harness in (".agents", ".claude"):
            base = agent / harness / "skills"
            if not base.is_dir():
                continue
            for folder in base.iterdir():
                if not (folder / "SKILL.md").is_file():
                    continue
                installed.add(folder.name)
                marker = folder / ".openbot-managed.json"
                if not marker.is_file():
                    continue
                try:
                    data = json.loads(marker.read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    continue
                if isinstance(data, dict) and data.get("managedBy") == "openbot":
                    managed.setdefault(folder.name, {"kind": "marker"})

    for lock_path in sorted(agents.glob("agent-*/.openbot/skills-lock.json")):
        try:
            data = json.loads(lock_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        records = data.get("skills") if isinstance(data, dict) else None
        if not isinstance(records, dict):
            continue
        for key, rec in records.items():
            if not isinstance(rec, dict):
                continue
            skill_id = str(rec.get("skillId") or key)
            if not (skill_id.startswith("openbot-curated-skill-")
                    or str(key).startswith("openbot-curated-skill-")):
                continue
            slug = rec.get("slug") or key
            if not isinstance(slug, str) or not slug:
                continue
            files = rec.get("files") if isinstance(rec.get("files"), dict) else {}
            children = sorted({
                parts[1] for name in files
                for parts in [str(name).split("/")]
                if len(parts) >= 3 and parts[0] == "skills" and parts[-1] == "SKILL.md"
            })
            children = [child for child in children if child != slug and child in installed]
            if children:
                for child in children:
                    managed[child] = {"kind": "pack", "pack": slug}
                managed[slug] = {"kind": "pack", "pack": slug}
            else:
                managed.setdefault(slug, {"kind": "curated"})
    return managed


def frontmatter_description(path):
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return ""
    if not text.startswith("---"):
        return ""
    for line in text.splitlines()[1:]:
        if line.strip() == "---":
            break
        if line.startswith("description:"):
            value = line.split(":", 1)[1].strip()
            if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
                value = value[1:-1]
            return value.replace('\\"', '"').strip()
    return ""


def skill_description(root, slug, owners, skill_dir):
    candidates = []
    if skill_dir is not None:
        candidates.append(skill_dir / "SKILL.md")
    for agent in owners:
        for harness in (".agents", ".claude"):
            candidates.append(root / "Agents" / agent / harness / "skills" / slug / "SKILL.md")
    for path in candidates:
        if path.is_file():
            text = frontmatter_description(path)
            if text:
                return text
    return ""


def repo_skill_dirs(root):
    """Return (repo clone path, slug -> skill folder) for openbot-skills."""
    candidates = []
    workspace = workspace_dir()
    if workspace is not None:
        candidates.append(workspace / "developer" / "openbot-skills")
    agents = root / "Agents"
    if agents.is_dir():
        candidates.extend(sorted(agents.glob("*/developer/openbot-skills")))
    for folder in candidates:
        skills_dir = folder / "skills"
        if not skills_dir.is_dir():
            continue
        found = {}
        for item in sorted(skills_dir.iterdir(), key=lambda p: p.name):
            if item.is_dir() and (item / "SKILL.md").is_file():
                found[item.name] = item
        return folder, found
    return None, {}


def legacy_path(slug, root):
    workspace = workspace_dir()
    for rel in LEGACY_CONFIGS.get(slug, ()):
        if rel.startswith("config."):
            candidate = workspace / rel if workspace is not None else None
        else:
            candidate = root / "Shared" / rel
        if candidate is not None and candidate.is_file():
            return candidate
    return None


def live_config_path(slug, root):
    standard = root / "Shared" / "openbot-config" / "skills" / slug / "config.json"
    if standard.is_file():
        return standard
    return legacy_path(slug, root)


def is_secret_key(key):
    low = key.lower()
    if low in SAFE_KEYS or low.endswith("_from_keys"):
        return False
    return low in SECRET_EXACT or any(word in low for word in SECRET_WORDS)


def is_safe_container(key):
    """A dict under one of these keys holds reference names, never secret values."""
    return key.lower() in SAFE_KEYS


def mask(value, counter, safe=False):
    """Return a copy with secret-like values replaced by ***.

    Inside safe containers such as headers_from_keys the strings are only names
    of headers or environment variables, so key names like CF-Access-Client-Secret
    are kept as they are.
    """
    if isinstance(value, dict):
        out = {}
        for key, item in value.items():
            key_text = str(key)
            if not safe and key_text.lower() in SAFE_KEYS:
                out[key] = mask(item, counter, safe=True)
            elif not safe and is_secret_key(key_text):
                out[key] = "***"
                counter["masked"] += 1
            else:
                out[key] = mask(item, counter, safe=safe)
        return out
    if isinstance(value, list):
        return [mask(item, counter, safe=safe) for item in value]
    return value


def load_config(path):
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return None, str(exc)
    return raw, None


def flatten(value, prefix=""):
    """Flatten nested config into (dotted key, scalar) rows for a table."""
    rows = []
    if isinstance(value, dict):
        if not value and prefix:
            rows.append((prefix, "{}"))
        for key, item in value.items():
            name = f"{prefix}.{key}" if prefix else str(key)
            rows.extend(flatten(item, name))
    elif isinstance(value, list):
        if not value and prefix:
            rows.append((prefix, "[]"))
        for index, item in enumerate(value):
            rows.extend(flatten(item, f"{prefix}[{index}]"))
    else:
        rows.append((prefix, value))
    return rows


def cell(text):
    return str(text).replace("|", "\\|")


def code(text):
    text = cell(text)
    if "`" in text:
        return f"`` {text} ``"
    return f"`{text}`"


def inventory(root):
    owners = installed_skills(root)
    repo_root, repo_skills = repo_skill_dirs(root)
    managed = openbot_managed_skills(root)
    counter = {"masked": 0}
    entries = []
    for slug in sorted(set(owners) | set(repo_skills)):
        slug_owners = owners.get(slug, [])
        skill_dir = repo_skills.get(slug)
        example_in_any = any(
            (root / "Agents" / agent / ".agents" / "skills" / slug / "config.example.json").is_file()
            for agent in slug_owners
        ) or (skill_dir is not None and (skill_dir / "config.example.json").is_file())
        path = live_config_path(slug, root)
        managed_info = managed.get(slug)
        base = {
            "slug": slug,
            "agents": len(slug_owners),
            "managed": managed_info is not None,
            "managed_kind": managed_info.get("kind") if managed_info else None,
            "managed_pack": managed_info.get("pack") if managed_info else None,
            "in_repo": skill_dir is not None,
            "repo_path": str(skill_dir) if skill_dir is not None else None,
            "config": str(path) if path is not None else None,
            "example": example_in_any,
            "frontmatter_description": skill_description(root, slug, slug_owners, skill_dir),
        }
        if path is None:
            entries.append(base)
            continue
        raw, error = load_config(path)
        base["updated"] = stamp(path)
        base["error"] = error
        if error is None:
            data = raw
            description = ""
            if isinstance(data, dict):
                data = dict(data)
                own = data.pop("description", None)
                if isinstance(own, str):
                    description = own.strip()
                paths_value = data.get("paths")
                if isinstance(paths_value, dict) and isinstance(paths_value.get("description"), str):
                    paths_copy = dict(paths_value)
                    nested = paths_copy.pop("description").strip()
                    data["paths"] = paths_copy
                    if not description:
                        description = nested
            base["description"] = description
            base["values"] = mask(data, counter)
        entries.append(base)
    return entries, counter["masked"]


def esc(value):
    return html.escape(str(value), quote=True)


def value_html(value):
    if value is None:
        return '<span class="empty">yok</span>'
    if isinstance(value, bool):
        return f"<code>{'true' if value else 'false'}</code>"
    if isinstance(value, str):
        if value == "":
            return '<span class="empty">(boş)</span>'
        if value == "***":
            return '<code class="mask">***</code>'
    return f"<code>{esc(value)}</code>"


def stamp_time(epoch):
    moment = datetime.fromtimestamp(epoch, TIMEZONE)
    return f"{moment.day} {MONTHS_TR[moment.month - 1]} {moment.year} {moment:%H:%M}"


def format_bytes(size):
    if size < 1024:
        return f"{size} B"
    if size < 1024 * 1024:
        return f"{size / 1024:.1f} KB"
    return f"{size / (1024 * 1024):.1f} MB"


def folder_stats(path):
    files = 0
    total = 0
    latest = 0.0
    for base, dirs, names in os.walk(path, followlinks=False):
        dirs[:] = [d for d in dirs if not os.path.islink(os.path.join(base, d))]
        for name in names:
            if name == GATE_STATE_NAME:
                continue
            item = pathlib.Path(base) / name
            try:
                if item.is_symlink() or not item.is_file():
                    continue
                info = item.stat()
            except OSError:
                continue
            files += 1
            total += info.st_size
            latest = max(latest, info.st_mtime)
    return files, total, latest


def top_entries(path):
    names = []
    try:
        for item in sorted(path.iterdir(), key=lambda p: p.name):
            if item.name == GATE_STATE_NAME:
                continue
            names.append(item.name + ("/" if item.is_dir() else ""))
    except OSError:
        pass
    return names


def storage_rows(root):
    shared = root / "Shared" / "openbot-config"
    bases = [("host", "host", shared / "host")]
    skills_dir = shared / "skills"
    skill_folders = []
    if skills_dir.is_dir():
        for folder in sorted(skills_dir.iterdir(), key=lambda p: p.name):
            if folder.is_dir():
                skill_folders.append(folder)
                bases.append((folder.name, f"skills/{folder.name}", folder))

    rows = []
    for scope, rel_base, base in bases:
        for kind in ("state", "temp"):
            folder = base / kind
            if not folder.is_dir():
                continue
            files, total, latest = folder_stats(folder)
            entries = top_entries(folder)
            if files == 0 and not entries:
                continue
            rows.append({
                "scope": scope,
                "is_skill": "/" in rel_base,
                "rel": f"{rel_base}/{kind}",
                "files": files,
                "bytes": total,
                "updated": stamp_time(latest) if latest else None,
                "entries": entries,
            })
    empty_scopes = [
        folder.name for folder in skill_folders
        if not (folder / "state").is_dir() and not (folder / "temp").is_dir()
    ]
    return rows, empty_scopes


CSS = """
* { box-sizing: border-box; }
[hidden] { display: none !important; }
html { background: #f6f4ef; color-scheme: light; }
html, body { margin: 0; }
body { --background: #f6f4ef; --foreground: #24211c; --muted-foreground: #6a655b; --muted: #eceae3; --card: #ffffff; --card-foreground: #24211c; --border: #d9d4c8; --accent: #9a5b13; --destructive: #b42318; --success: #2f7d32; --radius: 12px; background: #f6f4ef; color: var(--foreground); font-family: var(--font-sans, system-ui, -apple-system, "Segoe UI", sans-serif); font-size: 14px; line-height: 1.5; }
p { margin: 0; }
code { font-family: var(--font-mono, ui-monospace, SFMono-Regular, Menlo, monospace); font-size: 0.9em; background: var(--muted); padding: 1px 5px; border-radius: 5px; overflow-wrap: anywhere; }
.wrap { display: flex; flex-direction: column; gap: 16px; padding: 16px 18px 20px; }
.lede { color: var(--foreground); }
.hint { color: var(--muted-foreground); font-size: 12px; }
.empty { color: var(--muted-foreground); font-style: italic; }
.mask { color: var(--muted-foreground); letter-spacing: 1px; }
.tabs { display: flex; flex-wrap: wrap; gap: 4px; padding: 4px; background: var(--muted); border: 1px solid var(--border); border-radius: calc(var(--radius, 12px) + 2px); }
.tab { appearance: none; border: 1px solid transparent; background: transparent; color: var(--muted-foreground); padding: 8px 12px; border-radius: var(--radius, 10px); font: inherit; font-weight: 600; white-space: nowrap; cursor: pointer; }
.tab:hover { color: var(--foreground); }
.tab[aria-selected="true"] { background: var(--card); color: var(--foreground); border-color: var(--border); }
button:focus-visible { outline: none; border-color: var(--accent); }
.panel { display: flex; flex-direction: column; gap: 12px; }
.panel[hidden] { display: none; }
.stats { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 10px; }
.stat { background: var(--card); border: 1px solid var(--border); border-radius: var(--radius, 12px); padding: 12px 14px; color: var(--card-foreground, var(--foreground)); }
.stat .num { font-size: 26px; font-weight: 700; line-height: 1.1; }
.stat .lbl { font-weight: 600; margin-top: 2px; }
.stat .note { color: var(--muted-foreground); font-size: 12px; margin-top: 4px; }
.stat.good .num { color: var(--success); }
.stat.bad .num { color: var(--destructive); }
.card { background: var(--card); border: 1px solid var(--border); border-radius: var(--radius, 12px); padding: 14px; color: var(--card-foreground, var(--foreground)); display: flex; flex-direction: column; gap: 10px; }
.card h2 { font-size: 16px; margin: 0; }
.card h3 { font-size: 14px; margin: 0; }
.tablewrap { overflow-x: auto; -webkit-overflow-scrolling: touch; border: 1px solid var(--border); border-radius: var(--radius, 12px); background: var(--card); }
.tablewrap.wide table { min-width: 780px; }
.card .tablewrap { border-radius: 8px; }
table { width: 100%; border-collapse: collapse; font-size: 13px; }
th { text-align: left; color: var(--muted-foreground); font-weight: 600; padding: 8px 12px; border-bottom: 1px solid var(--border); white-space: nowrap; }
td { padding: 8px 12px; border-bottom: 1px solid var(--border); vertical-align: top; }
tr:last-child td { border-bottom: none; }
table.settings { table-layout: fixed; min-width: 560px; }
table.settings th.col-key { width: 31%; }
table.settings th.col-value { width: 33%; }
table.settings th.col-note { width: 36%; }
td.k { overflow-wrap: anywhere; }
td.note { color: var(--muted-foreground); font-size: 12px; line-height: 1.4; }
td.nowrap { white-space: nowrap; }
.back { appearance: none; border: 1px solid var(--border); background: var(--card); color: var(--foreground); border-radius: 8px; padding: 6px 10px; font: inherit; font-size: 13px; font-weight: 600; cursor: pointer; align-self: flex-start; }
.back:hover { background: var(--muted); }
.meta { display: flex; flex-direction: column; gap: 6px; }
.detail { display: flex; flex-direction: column; gap: 12px; }
.detail[hidden] { display: none; }
.detail-head { display: flex; flex-direction: column; gap: 8px; padding: 14px; background: var(--card); border: 1px solid var(--border); border-radius: var(--radius, 12px); color: var(--card-foreground, var(--foreground)); }
.detail-head h2 { font-size: 20px; margin: 0; overflow-wrap: anywhere; }
.path { overflow-wrap: anywhere; color: var(--muted-foreground); }
.badges { display: flex; flex-wrap: wrap; gap: 6px; }
.badge { font-size: 12px; padding: 2px 8px; border: 1px solid var(--border); border-radius: 999px; color: var(--muted-foreground); white-space: nowrap; }
.skill-link { appearance: none; background: transparent; border: none; padding: 0; font: inherit; font-weight: 700; color: var(--foreground); cursor: pointer; text-align: left; text-decoration: underline; text-underline-offset: 3px; text-decoration-color: var(--border); }
.skill-link:hover { text-decoration-color: var(--foreground); }
table.overview { table-layout: fixed; }
table.overview th, table.overview td { padding: 8px 8px; overflow-wrap: anywhere; }
table.overview th { white-space: normal; }
table.overview th.col-repo { white-space: nowrap; }
.col-skill { width: 15%; }
.col-repo { width: 11%; }
.col-purpose { width: 22%; }
.col-agents { width: 7%; }
.col-updated { width: 12%; }
.col-scope { width: 8%; }
.col-path { width: 25%; }
.badge.repo { white-space: nowrap; border-radius: 8px; line-height: 1.25; }
.repo-short { display: none; }
table.overview td.col-updated { white-space: normal; line-height: 1.35; }
table.managed { table-layout: fixed; }
table.managed th, table.managed td { padding: 8px 8px; overflow-wrap: anywhere; }
table.managed th { white-space: normal; }
table.managed .m-skill { width: 19%; }
table.managed .m-purpose { width: 29%; }
table.managed .m-agents { width: 10%; }
table.managed .m-state { width: 14%; }
table.managed .m-list { width: 28%; }
.pack-list summary { cursor: pointer; font-weight: 600; color: var(--foreground); }
.pack-list .pills { margin-top: 6px; max-height: 190px; overflow: auto; }
.tab .count { font-weight: 500; }
td.purpose { color: var(--muted-foreground); font-size: 12px; line-height: 1.4; }
.badge.bad { color: var(--destructive); border-color: var(--destructive); }
.alert { border: 1px solid var(--destructive); border-radius: 8px; padding: 8px 10px; color: var(--destructive); font-size: 13px; }
.pills { display: flex; flex-wrap: wrap; gap: 6px; }
.pills code { font-size: 12px; padding: 3px 7px; border: 1px solid var(--border); border-radius: 6px; }
.purpose-note { margin: 0; padding: 8px 10px; border: 1px solid var(--border); border-radius: 8px; background: var(--muted); color: var(--muted-foreground); font-size: 12.5px; line-height: 1.45; }
.purpose-note strong { color: var(--foreground); font-weight: 600; }
.tab-intro { margin: 0; padding: 8px 10px; border: 1px solid var(--border); border-radius: 8px; background: var(--card); color: var(--muted-foreground); font-size: 12.5px; line-height: 1.45; }
.count { color: var(--muted-foreground); font-weight: 400; font-size: 12px; }
.sep { color: var(--muted-foreground); }
.foot { display: flex; flex-direction: column; gap: 4px; color: var(--muted-foreground); font-size: 12px; border-top: 1px solid var(--border); padding-top: 10px; }
@media (max-width: 1000px) {
  .repo-long { display: none; }
  .repo-short { display: inline; }
}
@media (max-width: 560px) {
  .wrap { padding: 12px 12px 16px; }
  th, td { padding: 7px 6px; }
  td code { padding: 1px 3px; }
  .stat .num { font-size: 22px; }
  .col-path, .col-agents, .col-scope, .col-updated { display: none; }
  table.overview .col-skill { width: 29%; }
  table.overview .col-repo { width: 18%; }
  table.overview .col-purpose { width: 53%; }
}
"""

SCRIPT = """
(function () {
  var tabsNav = document.querySelector('.tabs');
  var tabs = Array.prototype.slice.call(document.querySelectorAll('[data-tab]'));
  var panels = Array.prototype.slice.call(document.querySelectorAll('[data-panel]'));
  var details = Array.prototype.slice.call(document.querySelectorAll('[data-skill-panel]'));
  function activate(name) {
    tabsNav.hidden = false;
    details.forEach(function (panel) { panel.hidden = true; });
    tabs.forEach(function (tab) {
      tab.setAttribute('aria-selected', tab.dataset.tab === name ? 'true' : 'false');
    });
    panels.forEach(function (panel) {
      panel.hidden = panel.dataset.panel !== name;
    });
    window.scrollTo(0, 0);
  }
  function openSkill(slug) {
    tabsNav.hidden = true;
    panels.forEach(function (panel) { panel.hidden = true; });
    details.forEach(function (panel) {
      panel.hidden = panel.dataset.skillPanel !== slug;
    });
    window.scrollTo(0, 0);
  }
  tabs.forEach(function (tab) {
    tab.addEventListener('click', function () { activate(tab.dataset.tab); });
  });
  Array.prototype.slice.call(document.querySelectorAll('[data-open-skill]')).forEach(function (button) {
    button.addEventListener('click', function () { openSkill(button.dataset.openSkill); });
  });
  Array.prototype.slice.call(document.querySelectorAll('[data-back]')).forEach(function (button) {
    button.addEventListener('click', function () { activate('overview'); });
  });
  activate('overview');
})();
"""


def entries_html(names, limit=8):
    if not names:
        return '<span class="empty">(boş)</span>'
    shown = [f"<code>{esc(name)}</code>" for name in names[:limit]]
    if len(names) > limit:
        shown.append(f'<span class="empty">+{len(names) - limit}</span>')
    return ' <span class="sep">·</span> '.join(shown)


def storage_inline(rows):
    if not rows:
        return '<span class="empty">yok</span>'
    parts = []
    for row in rows:
        kind = row["rel"].rsplit("/", 1)[-1]
        parts.append(
            f'<code>{esc(kind)}</code>: {row["files"]} dosya · {format_bytes(row["bytes"])}'
        )
    return "<br>".join(parts)


def storage_table(rows):
    if not rows:
        return ('<p class="empty">Bu skill için <code>state/</code> veya '
                '<code>temp/</code> klasörü yok.</p>')
    body_rows = []
    for row in rows:
        updated = esc(row["updated"]) if row["updated"] else '<span class="empty">yok</span>'
        body_rows.append(
            "<tr>"
            f"<td><code>{esc(row['rel'])}</code></td>"
            f"<td class=\"nowrap\">{row['files']}</td>"
            f"<td class=\"nowrap\">{format_bytes(row['bytes'])}</td>"
            f"<td class=\"nowrap\">{updated}</td>"
            f"<td>{entries_html(row['entries'])}</td>"
            "</tr>"
        )
    return (
        '<div class="tablewrap wide"><table><thead><tr>'
        '<th>Klasör</th><th>Dosya</th><th>Boyut</th><th>Son değişme</th>'
        '<th>Üst düzey içerik</th>'
        f'</tr></thead><tbody>{"".join(body_rows)}</tbody></table></div>'
    )


def config_body(entry):
    if not entry["config"]:
        body = '<p class="empty">Bu skill canlı config dosyası tutmuyor.</p>'
        if entry.get("example"):
            body += '<p class="hint"><code>config.example.json</code> var, canlı dosya yok.</p>'
        return body
    if entry.get("error"):
        return f'<div class="alert">Config okunamadı: <code>{esc(entry["error"])}</code></div>'
    rows = flatten(entry.get("values", {}))
    if not rows:
        return '<p class="empty">Bu config boş.</p>'
    slug = entry["slug"]
    rows_html = ""
    for key, value in rows:
        note = setting_note(slug, key)
        note_html = esc(note) if note else '<span class="empty">açıklama yok</span>'
        rows_html += (
            f'<tr><td class="k"><code>{esc(key)}</code></td>'
            f'<td>{value_html(value)}</td>'
            f'<td class="note">{note_html}</td></tr>'
        )
    return (
        '<div class="tablewrap"><table class="settings"><thead><tr>'
        '<th class="col-key">Ayar</th><th class="col-value">Değer</th>'
        '<th class="col-note">İşlevi</th>'
        f'</tr></thead><tbody>{rows_html}</tbody></table></div>'
    )


def compact_description(text, limit=170):
    text = " ".join(str(text).split())
    if not text:
        return ""
    if " Use " in text:
        text = text.split(" Use ", 1)[0].strip()
    if len(text) > limit:
        text = text[:limit - 1].rstrip() + "…"
    return text


def render_html(entries, masked, root):
    repo_root, _ = repo_skill_dirs(root)
    managed_entries = sorted(
        [e for e in entries if e.get("managed")], key=lambda e: e["slug"]
    )
    visible = [
        e for e in entries
        if not e.get("managed") and (e.get("in_repo") or e["agents"] > 0)
    ]

    def row_rank(entry):
        if entry.get("in_repo"):
            return 0 if entry["config"] else 1
        return 2 if entry["config"] else 3

    def purpose_for(entry):
        slug = entry["slug"]
        return (
            entry.get("description")
            or SKILL_PURPOSES.get(slug)
            or compact_description(entry.get("frontmatter_description", ""))
        )

    visible_sorted = sorted(visible, key=lambda e: (row_rank(e), e["slug"]))
    repo_visible = [e for e in visible_sorted if e.get("in_repo")]
    configured = [e for e in visible_sorted if e["config"]]
    without_config = [e for e in visible_sorted if not e["config"]]
    missing = [e for e in repo_visible if not e["config"] and e["example"]]

    managed_packs = {}
    managed_singles = []
    for entry in managed_entries:
        if entry.get("managed_kind") == "pack" and entry.get("managed_pack"):
            managed_packs.setdefault(entry["managed_pack"], []).append(entry)
        else:
            managed_singles.append(entry)
    managed_configured = [e for e in managed_entries if e["config"]]
    pack_skill_count = sum(len(members) for members in managed_packs.values())

    shared_count = sum(1 for e in configured if "/openbot-config/skills/" in e["config"])
    legacy_count = len(configured) - shared_count
    scanned = now_stamp()
    rows, _ = storage_rows(root)
    skill_storage = {}
    host_rows = []
    for row in rows:
        if row["scope"] == "host":
            host_rows.append(row)
        else:
            skill_storage.setdefault(row["scope"], []).append(row)

    config_note = f"{shared_count} skills/&lt;slug&gt;/ altında"
    if legacy_count:
        config_note += f", {legacy_count} repo dışı yolda"
    stats_html = (
        '<div class="stats">'
        f'<div class="stat"><div class="num">{len(visible_sorted)}</div><div class="lbl">Listelenen skill</div>'
        '<div class="note">managed olmayan kurulu + repo</div></div>'
        f'<div class="stat"><div class="num">{len(repo_visible)}</div><div class="lbl">Repo skill</div>'
        '<div class="note">openbot-skills</div></div>'
        f'<div class="stat good"><div class="num">{len(configured)}</div><div class="lbl">Canlı config</div>'
        f'<div class="note">{config_note}</div></div>'
        f'<div class="stat"><div class="num">{len(without_config)}</div><div class="lbl">Config\'siz</div>'
        '<div class="note">canlı config dosyası yok</div></div>'
        f'<div class="stat"><div class="num">{len(managed_entries)}</div><div class="lbl">OpenBot managed</div>'
        '<div class="note">ayrı sekmede özetlenir</div></div>'
        f'<div class="stat"><div class="num">{masked}</div><div class="lbl">Maskelenen alan</div>'
        '<div class="note">gizli değerler *** olarak gösterilir</div></div>'
        '</div>'
    )

    table_rows = []
    for entry in visible_sorted:
        slug = entry["slug"]
        configured_row = entry["config"] is not None
        if configured_row:
            if entry.get("error"):
                status = '<span class="badge bad">okunamadı</span>'
            else:
                count = len(flatten(entry.get("values", {})))
                status = f'<span class="badge">{count} ayar</span>'
            updated = esc(entry.get("updated", ""))
            config_cell = esc(entry["config"])
        else:
            status = '<span class="empty">—</span>'
            updated = '<span class="empty">—</span>'
            config_cell = '<span class="empty">yok</span>'
        repo_cell = (
            '<span class="badge repo"><span class="repo-long">openbot-skills</span><span class="repo-short">repo</span></span>'
            if entry.get("in_repo") else '<span class="empty">—</span>'
        )
        purpose = purpose_for(entry)
        purpose_html = esc(purpose) if purpose else '<span class="empty">tanım yok</span>'
        table_rows.append(
            "<tr>"
            f"<td class=\"col-skill\"><button class=\"skill-link\" data-open-skill=\"{esc(slug)}\">{esc(slug)}</button></td>"
            f"<td class=\"col-repo\">{repo_cell}</td>"
            f"<td class=\"purpose col-purpose\">{purpose_html}</td>"
            f"<td class=\"nowrap col-agents\">{entry['agents']} ajan</td>"
            f"<td class=\"col-updated\">{updated}</td>"
            f"<td class=\"col-scope\">{status}</td>"
            f"<td class=\"col-path\">{config_cell}</td>"
            "</tr>"
        )

    managed_note = ""
    if managed_entries:
        managed_note = (
            f" OpenBot managed {len(managed_entries)} skill, üstteki "
            "<strong>OpenBot managed</strong> sekmesinde özetlenir."
        )

    tabs_html = (
        '<nav class="tabs" role="tablist" aria-label="Skill görünümü">'
        '<button class="tab" type="button" role="tab" data-tab="overview" aria-selected="true">'
        f'Genel bakış <span class="count">{len(visible_sorted)}</span></button>'
        '<button class="tab" type="button" role="tab" data-tab="managed" aria-selected="false">'
        f'OpenBot managed <span class="count">{len(managed_entries)}</span></button>'
        '</nav>'
    )

    overview_html = ['<div class="panel" data-panel="overview">']
    overview_html.append(stats_html)
    overview_html.append(
        '<p class="tab-intro"><strong>Genel bakış:</strong> <code>openbot-skills</code> reposundaki tüm '
        'skill\'ler ile bu host\'a kurulu OpenBot managed olmayan skill\'leri tek tabloda listeler. '
        'Sıralama: repodan ve config\'i olan, repodan ve config\'i olmayan, repodan değil ama config\'i olan, '
        'repodan değil ve config\'i de olmayan. Ayrıntılar için skill adına basın.' + managed_note + '</p>'
    )
    if repo_root is None:
        overview_html.append(
            '<div class="alert"><strong>Repo bulunamadı:</strong> bu host\'ta '
            '<code>openbot-skills</code> klonu yok.</div>'
        )
    if missing:
        names = ", ".join(f"<code>{esc(e['slug'])}</code>" for e in missing)
        overview_html.append(
            f'<div class="alert"><strong>Eksik config:</strong> {names} için '
            '<code>config.example.json</code> var, canlı dosya yok.</div>'
        )
    overview_html.append(
        f'<div class="card"><h2>Skill\'ler <span class="count">{len(visible_sorted)}</span></h2>'
    )
    if visible_sorted:
        overview_html.append(
            '<div class="tablewrap"><table class="overview"><thead><tr>'
            '<th class="col-skill">Skill</th><th class="col-repo">Repo</th>'
            '<th class="purpose col-purpose">Ne yapıyor</th><th class="col-agents">Ajan</th>'
            '<th class="col-updated">Son güncelleme</th><th class="col-scope">Kapsam</th>'
            '<th class="col-path">Config yolu</th>'
            '</tr></thead><tbody>'
            + "".join(table_rows)
            + "</tbody></table></div>"
        )
        overview_html.append(
            '<p class="hint">Bir skill\'in canlı config, state ve temp ayrıntılarını görmek için adına basın.</p>'
        )
    else:
        overview_html.append('<p class="empty">Listelenecek skill yok.</p>')
    overview_html.append("</div></div>")

    def config_summary(items):
        configured_items = [e for e in items if e.get("config")]
        if not configured_items:
            return '<span class="empty">yok</span>'
        return f"{len(configured_items)} skill'de canlı config"

    def storage_summary(slugs):
        storage = []
        for slug in slugs:
            storage.extend(skill_storage.get(slug, []))
        if not storage:
            return '<span class="empty">yok</span>'
        scopes = sorted({row["scope"] for row in storage})
        files = sum(row["files"] for row in storage)
        total_bytes = sum(row["bytes"] for row in storage)
        return f"{len(scopes)} skill · {files} dosya · {format_bytes(total_bytes)}"

    managed_rows = []
    for pack_slug, members in sorted(managed_packs.items()):
        pack_entry = next((e for e in members if e["slug"] == pack_slug), members[0])
        pack_desc = SKILL_PURPOSES.get(pack_slug) or compact_description(purpose_for(pack_entry), 200)
        pack_desc_html = esc(pack_desc) if pack_desc else '<span class="empty">tanım yok</span>'
        member_slugs = sorted(e["slug"] for e in members)
        member_agents = max(e["agents"] for e in members) if members else 0
        pills = "".join(f"<code>{esc(slug)}</code>" for slug in member_slugs)
        list_html = (
            f'<details class="pack-list"><summary>{len(member_slugs)} skill</summary>'
            f'<div class="pills">{pills}</div></details>'
        )
        managed_rows.append(
            "<tr>"
            f'<td class="m-skill"><strong>{esc(pack_slug)}</strong> <span class="badge">paket</span></td>'
            f'<td class="purpose m-purpose">{pack_desc_html}</td>'
            f'<td class="nowrap m-agents">{member_agents} ajan</td>'
            f'<td class="m-state">{config_summary(members)}</td>'
            f'<td class="m-state">{storage_summary(member_slugs)}</td>'
            f'<td class="m-list">{list_html}</td>'
            "</tr>"
        )
    for entry in sorted(managed_singles, key=lambda e: e["slug"]):
        slug = entry["slug"]
        desc = purpose_for(entry)
        desc_html = esc(desc) if desc else '<span class="empty">tanım yok</span>'
        managed_rows.append(
            "<tr>"
            f'<td class="m-skill"><strong>{esc(slug)}</strong></td>'
            f'<td class="purpose m-purpose">{desc_html}</td>'
            f'<td class="nowrap m-agents">{entry["agents"]} ajan</td>'
            f'<td class="m-state">{config_summary([entry])}</td>'
            f'<td class="m-state">{storage_summary([slug])}</td>'
            f'<td class="m-list"><span class="empty">tek skill</span></td>'
            "</tr>"
        )

    managed_stats = (
        '<div class="stats">'
        f'<div class="stat"><div class="num">{len(managed_entries)}</div><div class="lbl">OpenBot managed</div>'
        '<div class="note">Genel bakışta gizlenir</div></div>'
        f'<div class="stat"><div class="num">{len(managed_packs)}</div><div class="lbl">Paket</div>'
        f'<div class="note">{pack_skill_count} skill içerir</div></div>'
        f'<div class="stat"><div class="num">{len(managed_singles)}</div><div class="lbl">Tekil managed skill</div>'
        '<div class="note">OpenBot yönetiminde</div></div>'
        f'<div class="stat{" good" if not managed_configured else ""}"><div class="num">{len(managed_configured)}</div><div class="lbl">Canlı config</div>'
        '<div class="note">managed skill\'lerde</div></div>'
        '</div>'
    )
    managed_panel = ['<div class="panel" data-panel="managed" hidden>']
    managed_panel.append(
        '<p class="tab-intro"><strong>OpenBot managed:</strong> OpenBot\'un yönettiği veya OpenBot tarafından '
        'yayınlanan paketlerden gelen skill\'ler. Genel bakış tablosuna karışmasın diye burada özetlenir; '
        'paketler tek satırda toplanır.</p>'
    )
    managed_panel.append(managed_stats)
    managed_panel.append(
        f'<div class="card"><h2>Yönetilen skill\'ler <span class="count">{len(managed_entries)}</span></h2>'
    )
    if managed_rows:
        managed_panel.append(
            '<div class="tablewrap wide"><table class="managed"><thead><tr>'
            '<th class="m-skill">Skill / paket</th><th class="m-purpose">Ne yapıyor</th>'
            '<th class="m-agents">Ajan</th><th class="m-state">Canlı config</th>'
            '<th class="m-state">State ve temp</th><th class="m-list">Kapsam</th>'
            '</tr></thead><tbody>'
            + "".join(managed_rows)
            + "</tbody></table></div>"
        )
        managed_panel.append(
            '<p class="hint">Bu skill\'ler Genel bakış tablosunda listelenmez. Paket satırındaki '
            '<em>skill</em> özetine basınca paketteki adları görebilirsiniz.</p>'
        )
    else:
        managed_panel.append('<p class="empty">OpenBot managed skill yok.</p>')
    managed_panel.append("</div></div>")

    # Detail view: opened from the overview table, shows config and this
    # skill's own state/temp folders together.
    detail_panels = []
    for entry in visible_sorted:
        slug = entry["slug"]
        purpose = purpose_for(entry)
        purpose_note = (
            f'<p class="purpose-note"><strong>Ne yapıyor:</strong> {esc(purpose)}</p>'
            if purpose else ""
        )
        badges = []
        if entry.get("in_repo"):
            badges.append('<span class="badge repo"><span class="repo-long">openbot-skills</span><span class="repo-short">repo</span></span>')
        else:
            badges.append('<span class="badge">repo dışı</span>')
        if entry["agents"]:
            badges.append(f'<span class="badge">{entry["agents"]} ajan</span>')
        else:
            badges.append('<span class="badge">0 ajan · kurulu değil</span>')
        if entry["config"]:
            badges.append('<span class="badge">canlı config</span>')
            badges.append(f'<span class="badge">güncellendi {esc(entry.get("updated", ""))}</span>')
            count = len(flatten(entry.get("values", {}))) if not entry.get("error") else 0
            badges.append(f'<span class="badge">{count} ayar</span>')
        else:
            badges.append('<span class="badge">config yok</span>')
        config_path_html = (
            f'<div class="path"><code>{esc(entry["config"])}</code></div>'
            if entry["config"] else ""
        )
        if entry.get("repo_path"):
            repo_line = f'<div class="path">Repo: <code>{esc(entry["repo_path"])}</code></div>'
        else:
            repo_line = '<div class="path">Repo: <span class="empty">openbot-skills dışı (yerel skill)</span></div>'
        detail_panels.append(
            f'<div class="detail" data-skill-panel="{esc(slug)}" hidden>'
            '<div class="detail-head">'
            '<button class="back" type="button" data-back>← Genel bakış</button>'
            f'<h2>{esc(slug)}</h2>'
            f'<div class="badges">{"".join(badges)}</div>'
            f'{purpose_note}'
            f'{repo_line}'
            '</div>'
            '<div class="card"><h3>Canlı config</h3>'
            f'{config_body(entry)}'
            f'{config_path_html}'
            '</div>'
            '<div class="card"><h3>State ve temp</h3>'
            f'{storage_table(skill_storage.get(slug, []))}'
            '</div>'
            '</div>'
        )

    footer_hidden = (
        f"{masked} gizli alan maskelendi." if masked else "Maskelenecek gizli alan yok."
    )
    host_note_html = ""
    if host_rows:
        parts = []
        for row in host_rows:
            parts.append(
                f'<code>{esc(row["rel"])}</code>: {row["files"]} dosya · {format_bytes(row["bytes"])}'
            )
        host_note_html = f'<span>Host geneli depolama: {" · ".join(parts)}.</span>'
    repo_note = (
        f'Kaynak repo: <code>{esc(repo_root)}</code> ({len(repo_visible)} skill).'
        if repo_root else "openbot-skills reposu bulunamadı."
    )

    return f"""<!doctype html>
<html lang="tr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>{CSS}</style>
</head>
<body>
<div class="wrap">
{tabs_html}
{"".join(overview_html)}
{"".join(managed_panel)}
{"".join(detail_panels)}
<footer class="foot">
<span>{repo_note} Bu host'taki (<code>{esc(root)}</code>) canlı config dosyaları; gizli değerler <code>***</code> olarak maskelenir, yalnız hangi ortam değişkeni adından okunacağı görünür. Son tarama: <strong>{scanned}</strong> (Europe/Istanbul).</span>
<span>{footer_hidden}</span>
{host_note_html}
<span>Bu sayfa anlık bir görüntüdür; günlük yenileme rutini içerik değiştiyse <code>scripts/skill_configs_page.py</code> çıktısını bu sayfaya yeniden yazar.</span>
</footer>
</div>
<script>{SCRIPT}</script>
</body>
</html>
"""


def normalized_html(html_text):
    """HTML with the scan clock replaced by a fixed token.

    Everything else, including rows, counts, config values, storage stats and
    the footer, stays in the hash, so any visible change moves the fingerprint.
    """
    return SCAN_STAMP.sub("Son tarama: <strong>SCAN</strong>", html_text)


def page_fingerprint(html_text):
    raw = normalized_html(html_text)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def marker_fingerprint(page_html):
    match = MARKER.search(str(page_html or ""))
    return match.group(1) if match else None


def finalize_page(html_text):
    """Return (page HTML with trailing marker, 16 hex fingerprint)."""
    fingerprint = page_fingerprint(html_text)
    marker = (
        f"<!-- skill-configs-dashboard {TEMPLATE_VERSION} "
        f"fingerprint={fingerprint} -->"
    )
    page = html_text.replace("</body>", f"{marker}\n</body>", 1)
    return page, fingerprint


def render_document(root):
    entries, masked = inventory(root)
    return finalize_page(render_html(entries, masked, root))


def main(argv):
    root = openbot_root()
    if "--json" in argv:
        entries, masked = inventory(root)
        print(json.dumps({"root": str(root), "masked": masked, "skills": entries},
                         indent=2, ensure_ascii=False))
        return 0
    if "--fingerprint" in argv:
        print(render_document(root)[1])
        return 0
    page, fingerprint = render_document(root)
    if "--all" in argv:
        print(json.dumps({"title": PAGE_TITLE, "icon": PAGE_ICON,
                          "fingerprint": fingerprint, "html": page},
                         ensure_ascii=False))
        return 0
    print(page)
    return 0


if __name__ == "__main__":
    sys.dont_write_bytecode = True
    sys.exit(main(sys.argv[1:]))
