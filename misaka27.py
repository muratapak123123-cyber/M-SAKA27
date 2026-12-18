import argparse
import json
import re
import shutil
import sys
from datetime import datetime
from pathlib import Path

AUTHOR_NAME = "Berat"
PROJECT_NAME = "Misaka27"
CURRENT_VERSION = "27.4"
DEFAULT_27_VERSIONS: list[str] = ["27.0", "27.1", "27.2", "27.3", CURRENT_VERSION]


def is_version_27(version: str) -> bool:
    return bool(
        re.fullmatch(
            r"27(?:\.\d+)*(?:[-_ ]?(?:beta|rc)\d*)?",
            version.strip().lower(),
        )
    )


def default_config() -> dict:
    return {
        "project": PROJECT_NAME,
        "designed_by": AUTHOR_NAME,
        "target_version": CURRENT_VERSION,
        "active_version": CURRENT_VERSION,
        "supported_versions": list(DEFAULT_27_VERSIONS),
        "tweaks": {
            "dynamic_island": {
                "enabled": False,
                "supported_27_versions": list(DEFAULT_27_VERSIONS),
            },
            "control_center_blur": {
                "enabled": False,
                "supported_27_versions": list(DEFAULT_27_VERSIONS),
            },
            "boot_sound": {
                "enabled": False,
                "supported_27_versions": list(DEFAULT_27_VERSIONS),
            },
            "apple_intelligence": {
                "enabled": False,
                "supported_27_versions": list(DEFAULT_27_VERSIONS),
            },
            "always_on_display": {
                "enabled": False,
                "supported_27_versions": list(DEFAULT_27_VERSIONS),
            },
        },
    }


def save_config(config_path: Path, config: dict) -> None:
    config_path.write_text(
        json.dumps(config, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def export_config(config: dict, export_path: Path) -> Path:
    target_path = export_path
    if target_path.suffix == "":
        target_path = target_path.with_suffix(".json")
    save_config(target_path, config)
    return target_path


def backup_existing_config(config_path: Path) -> Path | None:
    if not config_path.is_file():
        return None

    timestamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    backup_path = config_path.with_name(f"{config_path.name}.{timestamp}.bak")
    suffix = 1
    while backup_path.exists():
        backup_path = config_path.with_name(
            f"{config_path.name}.{timestamp}-{suffix}.bak"
        )
        suffix += 1

    shutil.copy2(config_path, backup_path)
    return backup_path


def reset_config(config_path: Path) -> dict:
    backup_path = backup_existing_config(config_path)
    fresh = default_config()
    save_config(config_path, fresh)
    if backup_path is not None:
        print(f"Önceki profil yedeklendi: {backup_path}")
    return fresh


def normalize_tweak_name(name: str) -> str:
    return name.strip().lower().replace("-", "_").replace(" ", "_")


def migrate_to_27_schema(config: dict) -> dict:
    if not isinstance(config, dict):
        return default_config()

    base = default_config()
    config.setdefault("project", PROJECT_NAME)
    config.setdefault("designed_by", AUTHOR_NAME)

    target = str(config.get("target_version", base["target_version"])).strip()
    if not is_version_27(target):
        target = CURRENT_VERSION
    config["target_version"] = target

    active_ver = str(config.get("active_version", target)).strip()
    if not is_version_27(active_ver):
        active_ver = target
    config["active_version"] = active_ver

    supported = config.get("supported_versions")
    if not isinstance(supported, list) or not supported:
        config["supported_versions"] = list(DEFAULT_27_VERSIONS)
    else:
        filtered = [str(v).strip() for v in supported if is_version_27(str(v))]
        for default_ver in DEFAULT_27_VERSIONS:
            if default_ver not in filtered:
                filtered.append(default_ver)
        config["supported_versions"] = filtered

    if active_ver not in config["supported_versions"]:
        config["supported_versions"].append(active_ver)

    raw_tweaks = config.get("tweaks")
    migrated_tweaks: dict[str, dict] = {}
    if isinstance(raw_tweaks, dict):
        for raw_name, raw_val in raw_tweaks.items():
            norm_name = normalize_tweak_name(str(raw_name))
            if not norm_name:
                continue
            if isinstance(raw_val, bool):
                migrated_tweaks[norm_name] = {
                    "enabled": raw_val,
                    "supported_27_versions": list(DEFAULT_27_VERSIONS),
                }
            elif isinstance(raw_val, dict):
                enabled = bool(raw_val.get("enabled", False))
                ver_list = raw_val.get("supported_27_versions")
                if isinstance(ver_list, list) and ver_list:
                    clean_vers = [
                        str(v).strip() for v in ver_list if is_version_27(str(v))
                    ]
                else:
                    clean_vers = list(DEFAULT_27_VERSIONS)
                if CURRENT_VERSION not in clean_vers:
                    clean_vers.append(CURRENT_VERSION)
                migrated_tweaks[norm_name] = {
                    "enabled": enabled,
                    "supported_27_versions": clean_vers,
                }
    config["tweaks"] = migrated_tweaks
    return config


def load_config(config_path: Path) -> dict:
    if not config_path.exists():
        config = default_config()
        save_config(config_path, config)
        return config
    raw = json.loads(config_path.read_text(encoding="utf-8"))
    return migrate_to_27_schema(raw)


def validate_config(config: dict) -> list[str]:
    errors: list[str] = []

    if not isinstance(config, dict):
        return ["Kök yapı geçerli bir JSON nesnesi (dict) değil."]

    for field in ("project", "designed_by"):
        value = config.get(field)
        if not isinstance(value, str) or not value.strip():
            errors.append(f"'{field}' boş olmayan bir metin (str) olmalı.")

    for ver_field in ("target_version", "active_version"):
        ver_val = config.get(ver_field)
        if not isinstance(ver_val, str) or not is_version_27(ver_val):
            errors.append(f"'{ver_field}' geçerli bir 27.x sürümü olmalı.")

    supported_versions = config.get("supported_versions")
    if not isinstance(supported_versions, list) or not supported_versions:
        errors.append("'supported_versions' en az bir 27 sürümü içermeli.")
    else:
        for v in supported_versions:
            if not isinstance(v, str) or not is_version_27(v):
                errors.append(f"Desteklenen sürümlerde geçersiz değer: '{v}'")

    tweaks = config.get("tweaks")
    if not isinstance(tweaks, dict):
        errors.append("'tweaks' alanı bir sözlük (dict) olmalı.")
    else:
        for name, info in tweaks.items():
            if not isinstance(name, str) or name != normalize_tweak_name(name):
                errors.append(f"'{name}' anahtarı standart formatta değil.")
            if not isinstance(info, dict):
                errors.append(f"'{name}' yapılandırması nesne (dict) olmalı.")
                continue
            if not isinstance(info.get("enabled"), bool):
                errors.append(f"'{name}.enabled' boolean olmalı.")
            ver_list = info.get("supported_27_versions")
            if not isinstance(ver_list, list) or not ver_list:
                errors.append(f"'{name}.supported_27_versions' boş olamaz.")
            else:
                for v in ver_list:
                    if not isinstance(v, str) or not is_version_27(v):
                        errors.append(f"'{name}' için geçersiz 27 sürümü: '{v}'")

    return errors


def import_config(
    import_path: Path, target_config_path: Path
) -> tuple[bool, str, dict | None]:
    resolved_path = import_path
    if not resolved_path.exists() and resolved_path.suffix == "":
        candidate = resolved_path.with_suffix(".json")
        if candidate.exists():
            resolved_path = candidate

    if not resolved_path.exists():
        return (
            False,
            f"Hata: İçe aktarılacak profil bulunamadı ({import_path}).",
            None,
        )

    try:
        raw = json.loads(resolved_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        return False, f"Hata: Profil JSON dosyası bozuk ({exc}).", None

    migrated = migrate_to_27_schema(raw)
    errors = validate_config(migrated)
    if errors:
        return (
            False,
            "Hata: Profil doğrulama hataları içeriyor: " + "; ".join(errors),
            None,
        )

    backup_path = backup_existing_config(target_config_path)
    save_config(target_config_path, migrated)
    backup_message = (
        f" (mevcut profil yedeklendi: {backup_path})"
        if backup_path is not None
        else ""
    )
    return (
        True,
        f"Profil içe aktarıldı: {resolved_path} -> {target_config_path}{backup_message}",
        migrated,
    )


def add_tweak(
    config: dict,
    tweak_name: str,
    enabled: bool = False,
    versions: list[str] | None = None,
) -> tuple[bool, str]:
    normalized = normalize_tweak_name(tweak_name)
    if not normalized:
        return False, "Geçerli bir tweak adı girilmedi."

    tweaks = config.setdefault("tweaks", {})
    if not isinstance(tweaks, dict):
        return False, "'tweaks' alanı bir sözlük (dict) olmalı."

    if normalized in tweaks:
        return False, f"'{normalized}' zaten listede mevcut."

    ver_list = versions or list(
        config.get("supported_versions", DEFAULT_27_VERSIONS)
    )
    invalid = [v for v in ver_list if not is_version_27(v)]
    if invalid:
        return (
            False,
            f"27 serisi olmayan sürüm tespit edildi: {', '.join(invalid)}",
        )

    tweaks[normalized] = {
        "enabled": bool(enabled),
        "supported_27_versions": ver_list,
    }
    return (
        True,
        f"'{normalized}' eklendi ({'Aktif' if enabled else 'Pasif'}, Sürümler: {', '.join(ver_list)}).",
    )


def add_preset_tweaks(config: dict, enabled: bool = False) -> list[str]:
    messages: list[str] = []
    preset_names = ("apple_intelligence", "always_on_display")
    tweaks = config.setdefault("tweaks", {})

    for name in preset_names:
        if name not in tweaks:
            _, msg = add_tweak(config, name, enabled=enabled)
            messages.append(msg)
        else:
            if CURRENT_VERSION not in tweaks[name].get("supported_27_versions", []):
                tweaks[name].setdefault("supported_27_versions", []).append(CURRENT_VERSION)
            if enabled:
                tweaks[name]["enabled"] = True
                messages.append(f"'{name}' aktif edildi ({CURRENT_VERSION} dahil).")
            else:
                messages.append(f"'{name}' zaten mevcut ({CURRENT_VERSION} dahil).")
    return messages


def set_tweak_state(config: dict, tweak_name: str, enabled: bool) -> bool:
    normalized = normalize_tweak_name(tweak_name)
    tweaks = config.get("tweaks", {})
    if not isinstance(tweaks, dict) or normalized not in tweaks:
        return False
    tweaks[normalized]["enabled"] = enabled
    return True


def set_active_version(config: dict, version: str) -> tuple[bool, str]:
    cleaned = version.strip()
    if not is_version_27(cleaned):
        return (
            False,
            f"'{cleaned}' geçerli bir 27 sürümü değil (örnek: {', '.join(DEFAULT_27_VERSIONS)}).",
        )

    config["active_version"] = cleaned
    config["target_version"] = cleaned
    supported = config.setdefault(
        "supported_versions", list(DEFAULT_27_VERSIONS)
    )
    if cleaned not in supported:
        supported.append(cleaned)
    return True, f"Aktif 27 sürümü '{cleaned}' olarak ayarlandı."


def check_compatibility(
    config: dict, version: str | None = None
) -> list[str]:
    check_ver = (version or str(config.get("active_version", CURRENT_VERSION))).strip()
    results: list[str] = []

    if not is_version_27(check_ver):
        return [f"HATA: '{check_ver}' 27 serisiyle uyumlu değil."]

    tweaks = config.get("tweaks", {})
    for name, info in tweaks.items():
        supported_27 = info.get("supported_27_versions", [])
        state = "Aktif" if info.get("enabled") else "Pasif"
        if check_ver in supported_27:
            results.append(
                f"[UYUMLU] {name} ({state}) -> {check_ver} destekleniyor."
            )
        else:
            results.append(
                f"[KONTROL GEREKİR] {name} ({state}) -> {check_ver} listesinde değil."
            )
    return results


def main() -> None:
    parser = argparse.ArgumentParser(
        description=f"{PROJECT_NAME} CLI ({CURRENT_VERSION} Uyumlu) - {AUTHOR_NAME} tarafından tasarlandı"
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=Path("misaka27_config.json"),
        help="Yapılandırma dosyası yolu",
    )
    parser.add_argument(
        "--info",
        action="store_true",
        help="Proje, tasarımcı ve 27 sürüm bilgisini göster",
    )
    parser.add_argument(
        "--set-version",
        metavar="VER",
        help=f"Aktif 27 sürümünü ayarla (örnek: {CURRENT_VERSION})",
    )
    parser.add_argument(
        "--versions",
        metavar="VER_LIST",
        help=f"Virgülle ayrılmış 27 sürümleri (örnek: {','.join(DEFAULT_27_VERSIONS)})",
    )
    parser.add_argument(
        "--check-compat",
        action="store_true",
        help="Aktif 27 sürümü için tweak uyumluluğunu kontrol et",
    )
    parser.add_argument(
        "--list-tweaks",
        action="store_true",
        help="Tanımlı özelleştirmeleri listele",
    )
    parser.add_argument(
        "--add-tweak",
        metavar="TWEAK",
        help="Yeni bir özelleştirme ekle",
    )
    parser.add_argument(
        "--add-preset-tweaks",
        action="store_true",
        help="Apple Yapay Zeka ve Her Zaman Açık Ekran tweak'lerini ekle",
    )
    parser.add_argument(
        "--active",
        action="store_true",
        help="Eklenen veya seçilen özelleştirmeyi doğrudan aktif başlat",
    )
    parser.add_argument(
        "--enable",
        metavar="TWEAK",
        help="Belirtilen özelleştirmeyi aktif yap",
    )
    parser.add_argument(
        "--disable",
        metavar="TWEAK",
        help="Belirtilen özelleştirmeyi pasif yap",
    )
    parser.add_argument(
        "--export",
        metavar="DOSYA",
        type=Path,
        help="Mevcut yapılandırmayı belirtilen JSON/profil dosyasına aktar",
    )
    parser.add_argument(
        "--import",
        dest="import_file",
        metavar="DOSYA",
        type=Path,
        help="Dışa aktarılan profil JSON dosyasını yükle",
    )
    parser.add_argument(
        "--reset",
        action="store_true",
        help=f"Yapılandırmayı varsayılan {CURRENT_VERSION} ayarlarına sıfırla",
    )
    parser.add_argument(
        "--validate",
        action="store_true",
        help="27 uyumlu yapılandırma dosyasını doğrula",
    )
    args = parser.parse_args()

    try:
        config = load_config(args.config)
    except json.JSONDecodeError as exc:
        print(f"Hata: JSON ayrıştırılamadı ({exc})")
        return

    changed = False

    if args.reset:
        config = reset_config(args.config)
        print(
            f"Yapılandırma varsayılan {config['active_version']} ayarlarına sıfırlandı."
        )

    if args.import_file:
        ok, msg, imported_cfg = import_config(args.import_file, args.config)
        print(msg)
        if ok and imported_cfg is not None:
            config = imported_cfg
        else:
            return

    if args.set_version:
        ok, msg = set_active_version(config, args.set_version)
        print(msg)
        changed = changed or ok

    if args.info:
        print(f"Proje: {config.get('project', PROJECT_NAME)}")
        print(f"Tasarlayan: {config.get('designed_by', AUTHOR_NAME)}")
        print(f"Aktif Sürüm: {config.get('active_version')}")
        print(
            f"Desteklenen 27 Sürümleri: {', '.join(config.get('supported_versions', []))}"
        )

    custom_versions = None
    if args.versions:
        custom_versions = [
            v.strip() for v in args.versions.split(",") if v.strip()
        ]

    if args.add_preset_tweaks:
        for msg in add_preset_tweaks(config, enabled=args.active):
            print(msg)
        changed = True

    if args.add_tweak:
        ok, message = add_tweak(
            config,
            args.add_tweak,
            enabled=args.active,
            versions=custom_versions,
        )
        print(message)
        changed = changed or ok

    if args.enable:
        if set_tweak_state(config, args.enable, True):
            print(f"'{normalize_tweak_name(args.enable)}' aktif edildi.")
            changed = True
        else:
            print(f"Uyarı: '{args.enable}' bulunamadı.")

    if args.disable:
        if set_tweak_state(config, args.disable, False):
            print(f"'{normalize_tweak_name(args.disable)}' pasif edildi.")
            changed = True
        else:
            print(f"Uyarı: '{args.disable}' bulunamadı.")

    if changed:
        save_config(args.config, config)

    if args.export:
        saved_path = export_config(config, args.export)
        print(f"Yapılandırma dışa aktarıldı: {saved_path}")

    if args.check_compat:
        for line in check_compatibility(config):
            print(line)

    if args.validate:
        errors = validate_config(config)
        if not errors:
            print(f"Doğrulama başarılı: {CURRENT_VERSION} uyumlu yapılandırma geçerli.")
        else:
            print("Doğrulama hataları bulundu:")
            for err in errors:
                print(f"- {err}")

    if args.list_tweaks or (
        not args.info
        and not changed
        and not args.validate
        and not args.check_compat
        and not args.export
        and not args.reset
        and not args.import_file
    ):
        print(f"Aktif 27 Sürümü: {config.get('active_version')}")
        tweaks = config.get("tweaks", {})
        if not isinstance(tweaks, dict) or not tweaks:
            print("Henüz tanımlı tweak yok.")
        else:
            for name, info in tweaks.items():
                durum = "Aktif" if info.get("enabled") else "Pasif"
                vers = ", ".join(info.get("supported_27_versions", []))
                print(f"- {name}: {durum} [{vers}]")


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        if stream is not None and hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    main()