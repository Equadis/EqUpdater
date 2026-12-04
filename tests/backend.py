"""The logic the tests exercise, in one namespace, with no user interface.

Every name here is the one the 3.0 launcher runs (``equpdater.core`` and the
shared modules). Patch through ``tests.ns.patch_all`` so the patch reaches the
module a function actually lives in. Import it inside ``setUp`` when a test
file reloads ``equpdater``.
"""

import json  # noqa: F401
import hashlib  # noqa: F401
import os  # noqa: F401
import sys  # noqa: F401
import ssl  # noqa: F401
import re  # noqa: F401
import subprocess  # noqa: F401
import urllib.request  # noqa: F401
import shutil  # noqa: F401
import stat  # noqa: F401
import struct  # noqa: F401
import time  # noqa: F401
import math  # noqa: F401
import threading  # noqa: F401
import queue  # noqa: F401
from equpdater import (branding, diagnostics, gamepaths, gitlocal, i18n, logindoctor, lootgate, mpq, octolauncher, platforms)  # noqa: F401
from equpdater.i18n import (N_, tr)  # noqa: F401
from equpdater.config import (APP_DATA_DIR, BACKUP_DIR, CONFIG_FILE, bootstrap_config, ensure_dir, load_config, new_addon_record, new_mod_record, update_config)  # noqa: F401
from equpdater.gitcompare import (GIT_HOSTS, Ancestry, ancestry, canonical_repo_url, forge_named, repo_ref, same_repo, short as short_sha, split_repo_url)  # noqa: F401
from equpdater.hashing import (files_hash, folder_hash)  # noqa: F401
from equpdater.planner import (CAUSE_LOOKUP, Component, plan, skipped_notably, updatable)  # noqa: F401
from equpdater.states import (Action, Plan, Status)  # noqa: F401
from equpdater.news import (ANNOUNCEMENTS_FORUM_ID, CHANGELOG_FORUM_ID, ForumBlockedError, ForumError, fetch_first_post, fetch_forum_page, fetch_latest_post, fetch_news_feed, fetch_topic_list, is_challenge_page, newest_first)  # noqa: F401
from equpdater.core import (tweaks as core_tweaks, logsink)  # noqa: F401
from equpdater.core.tweaks import (PRISTINE_WOW_PATH, _LOCALE_ASSERT_OFFSET, _LOCALE_TAG_OFFSET, _LOCALE_INDEX_OFFSET, _LOCALE_NAME_OFFSET, LOCALE_NAMES, LOCALES, DEFAULT_LOCALE, locale_patches, client_exe_locked, CLOSE_THE_GAME, read_pristine_wow, refresh_pristine_wow, write_config_wtf, sound_channels, update_config_wtf, TWEAKS_DEFAULTS, TWEAKS_ITEMS, TWEAKS_LIMITS, _FOV_REFS, fov_default_for_display, _DISPLAY_FALLBACK, _get_display_info_safe, _query_display_info, load_tweaks_config, save_tweaks_config)  # noqa: F401
from equpdater.core.errors import (_api_json, _describe_net_error, _error_chain, describe_install_error)  # noqa: F401
from equpdater.core.mods import (CUSTOM_MOD_DIR, CUSTOM_MOD_EXTS, CUSTOM_MOD_HOSTS, CUSTOM_ZIP_MAX_BYTES, DLL_LOAD_ORDER, DXVK_CONF_CONTENT, GAME_TOP_FOLDERS, GITHUB_API, MODS_REGISTRY, MOD_LOOKUPS, RELEASE_KINDS, UPDATER_CHECK_TTL, UPDATER_REPO, _MOD_VERSION_CACHE_TTL, _MOD_VERSION_STARTUP_MAX_AGE, _check_digest, _codeberg_latest, _custom_asset_entry, _custom_mod_host, _custom_mod_id, _custom_rec_id, _dll_key, _dlls_txt_path, _fetch_release_cached, _gitea_latest, _github_latest, _install_mod_zip, _invalidate_dll_cache, _note_lookup, _parse_version, _pick_asset, _read_lines, _release_latest, _release_version, _restore_mod_files, _same_source, _sha256_file, _slim_release, _sorted_dll_lines, _stash_mod_files, _write_dlls_txt, _write_dxvk_conf, _write_whole, add_custom_asset_mod, add_custom_mod, add_dll, backup_component, custom_asset_pattern, custom_files_conflict, custom_mod_conflict, custom_mod_entry, ensure_dll, fetch_mod_latest_version_cached, fetch_updater_latest_tag, forget_custom_mod, identify_installed_release, install_mod, load_custom_mods, mod_component, mod_dll_name, mod_files_on_disk, mod_found_files, mod_has_files, mod_installed_files_present, mod_lookup_line, mod_plan, mod_source_label, mod_supports_update_check, mod_twins, mod_zip_dll, mod_zip_plan, parse_mod_release_link, reconcile_dlls_txt, release_asset, release_by_tag, release_dlls, release_mod_files, remove_dll, uninstall_mod, updater_update_available)  # noqa: F401
from equpdater.core.errors import (DDOS_CHECK, DdosCheckError, _refuse_challenge)  # noqa: F401
from equpdater.core.addons import (ADDONS_CATALOG_TTL, ADDONS_URL, ADDONS_VERIFY_TTL, ADDON_ANCESTRY_CACHE_MAX, ADDON_ANCESTRY_RETRY, ADDON_FAILURES, ADDON_GIT_HOSTS, ADDON_LOOKUP_FAILURES, ADDON_SHA_CACHE_TTL, ADDON_STATUS_NAMES, ADDON_ZIP_HOSTS, BLOCKED_ADDONS, CURATED_ADDONS, LISTED_ADDONS, PFUI_DEFAULT_PROFILE, RECOMMENDED_ADDONS, _ADDON_CONFLICT_LOGGED, _ARCHIVES, _ARCHIVES_MAX, _ARCHIVE_KEEP, _GIT_REFS_MAX, _MARK, _PFUI_CHAT_BEGIN, _PFUI_CHAT_END, _PFUI_MARK_BEGIN, _PFUI_MARK_END, _PFUI_PREFIXES, _PFUI_STRIP_RE, _SHA, _commit_from_archive, _download_archive, _git_parts, _git_refs_sha, _log_addon_dir_state, _lua_value, _rmtree_force, _same_git_repo, _slim_addon_catalog, addon_ancestry, addon_cached_sha, addon_component, addon_failure, addon_install_source, addon_is_managed, addon_lookup_reason, addon_offers_replace, addon_remote_sha, addon_zip_url, addons_path, archive_commit, check_custom_addon_url, fetch_addons_catalog, install_addon_files, is_allowed_git_url, parse_wow_colored, patch_pfui_default_profile, read_toc_file, strip_wow_colors, writable_addons_path)  # noqa: F401
from equpdater.core.mods_ops import (ModsOps)  # noqa: F401
from equpdater.core.mods_rows import (ModsRows)  # noqa: F401
from equpdater.core.addons_ops import (AddonsOps)  # noqa: F401
from equpdater.core.mods_rows import (ModsRows)  # noqa: F401
from equpdater.core.mpq_ops import (MPQ_PATCHES, download_mpq, fetch_mpq_sha256, mpq_patch_for, resolve_mpq_source, sha256_file)  # noqa: F401
from equpdater.core.mpq_page_ops import (MpqPageOps)  # noqa: F401
from equpdater.core.mpq_ops import (_MPQ_RELEASE_CACHE, _MPQ_RELEASE_TTL)  # noqa: F401
from equpdater.core.settings_ops import (SettingsOps)  # noqa: F401
from equpdater.core.launch_funcs import (ENV_PROBLEMS, LAUNCH_OUTPUT, LAUNCH_PROBLEMS, LAUNCH_WATCH_MS, enforce_autoloot, env_problem_text, get_client_version, launch_problem_text, remove_wdb)  # noqa: F401
from equpdater.core.launch_ops import (LaunchOps)  # noqa: F401
from equpdater.core.manifest import (CLIENT_TORRENT_URL, _bdecode, _is_torrent_excluded, _torrent_excluded_files, fetch_torrent, torrent_version)  # noqa: F401
from equpdater.core.net import (SYSTEM_CA_BUNDLES, ca_bundles, make_ssl_context, SSL_CTX, CA_SOURCES, ALLOWED_DOWNLOAD_HOSTS, _check_url, _HttpsOnlyRedirectHandler, _SECURE_OPENER, secure_urlopen)  # noqa: F401
from equpdater.core.errors import UA  # noqa: F401
from equpdater.core.logsink import log  # noqa: F401
from equpdater.core.ops_host import AutoDialogs, OpsHost  # noqa: F401
