# -*- coding: utf-8; -*-
# SPDX-FileCopyrightText: 2024-2025 Medulla, http://www.medulla-tech.io
# SPDX-License-Identifier: GPL-3.0-or-later
from mmc.core.version import getMedullaVersion as getVersion, getMedullaRevision as getRevision
from mmc.support.config import PluginConfig, PluginConfigFactory
from mmc.core.tasks import TaskManager
from mmc.plugins.store.config import StoreConfig
from pulse2.database.store import StoreDatabase
import logging
import urllib.request
import urllib.error
import urllib.parse
import hashlib
import json
import ssl
import os
import subprocess
import shutil
import threading
import time
import base64
from Cryptodome.Cipher import AES
from Cryptodome.Util.Padding import pad

VERSION = "1.0.0"
APIVERSION = "1:0:0"
USER_AGENT = "Medulla-Agent/%s" % VERSION
logger = logging.getLogger()
_sync_lock = threading.Lock()

def getApiVersion():
    return APIVERSION

def activate():
    logger = logging.getLogger()
    config = StoreConfig("store")
    if config.disable:
        logger.warning("Plugin store: disabled by configuration.")
        return False
    if not StoreDatabase().activate(config):
        logger.error("Plugin store: an error occurred during the database initialization")
        return False

    # The task manager runs in the reactor thread: only start the sync thread from there
    if config.store_api_url and config.store_api_keyAES32 and config.sync_cron:
        try:
            TaskManager().addTask(
                "store.sync_packages",
                (sync_packages_async,),
                cron_expression=config.sync_cron,
            )
        except Exception as e:
            logger.error(f"Plugin store: scheduled sync not started, invalid sync_cron '{config.sync_cron}': {e}")
    return True

# ============================================
# Store API helper
# ============================================

def _generate_auth_header(config):
    """Generate AES-256-CBC encrypted auth header (same pattern as security module)"""
    if not config.store_api_keyAES32:
        return None
    key = config.store_api_keyAES32.encode('utf-8')
    plaintext = f"{config.auth_uuid}:{int(time.time())}"
    iv = os.urandom(16)
    cipher = AES.new(key, AES.MODE_CBC, iv)
    encrypted = cipher.encrypt(pad(plaintext.encode('utf-8'), AES.block_size))
    signature = base64.b64encode(iv + encrypted).decode('utf-8')
    return f'Bearer {config.auth_uuid}:{signature}'

def _store_api_get(endpoint, params=None):
    """Call the remote store API

    Args:
        endpoint: API endpoint (e.g. 'softwares')
        params: dict of query parameters

    Returns:
        dict with API response
    """
    config = StoreConfig("store")
    if not config.store_api_url:
        logger.error("Store API URL not configured in store.ini [store_api] url")
        return None

    base_url = config.store_api_url.rstrip('/')
    url = base_url + '/' + endpoint.lstrip('/')

    if params:
        query = urllib.parse.urlencode({k: v for k, v in params.items() if v is not None and v != ''})
        if query:
            url += '?' + query

    headers = {'Accept': 'application/json', 'User-Agent': USER_AGENT}
    auth = _generate_auth_header(config)
    if auth:
        headers['Authorization'] = auth
    req = urllib.request.Request(url, headers=headers, method='GET')

    ssl_context = None
    if config.store_api_skip_ssl:
        ssl_context = ssl.create_default_context()
        ssl_context.check_hostname = False
        ssl_context.verify_mode = ssl.CERT_NONE

    try:
        with urllib.request.urlopen(req, timeout=config.store_api_timeout, context=ssl_context) as response:
            return json.loads(response.read().decode('utf-8'))
    except urllib.error.HTTPError as e:
        logger.error(f"Store API HTTP error {e.code}: {url}")
        return None
    except Exception as e:
        logger.error(f"Store API error: {e}")
        return None

def _store_api_post(endpoint, data):
    """Call the remote store API with POST

    Args:
        endpoint: API endpoint (e.g. 'subscriptions')
        data: dict to send as JSON body

    Returns:
        dict with API response
    """
    config = StoreConfig("store")
    if not config.store_api_url:
        logger.error("Store API URL not configured")
        return None

    base_url = config.store_api_url.rstrip('/')
    url = base_url + '/' + endpoint.lstrip('/')

    body = json.dumps(data).encode('utf-8')
    headers = {
        'Accept': 'application/json',
        'Content-Type': 'application/json',
        'User-Agent': USER_AGENT
    }
    auth = _generate_auth_header(config)
    if auth:
        headers['Authorization'] = auth

    req = urllib.request.Request(url, data=body, headers=headers, method='POST')

    ssl_context = None
    if config.store_api_skip_ssl:
        ssl_context = ssl.create_default_context()
        ssl_context.check_hostname = False
        ssl_context.verify_mode = ssl.CERT_NONE

    try:
        with urllib.request.urlopen(req, timeout=config.store_api_timeout, context=ssl_context) as response:
            return json.loads(response.read().decode('utf-8'))
    except urllib.error.HTTPError as e:
        logger.error(f"Store API POST HTTP error {e.code}: {url}")
        try:
            answer = json.loads(e.read().decode('utf-8'))
        except ValueError:
            answer = None
        if isinstance(answer, dict) and answer.get('error'):
            return {'success': False, 'error': answer['error']}
        return {'success': False, 'error': f'Store API returned HTTP {e.code}'}
    except Exception as e:
        logger.error(f"Store API POST error: {e}")
        return None

# ============================================
# Exported XMLRPC functions
# ============================================

def _enrich_with_local_packages(data):
    """Enrich software list with local package existence info from packages API"""
    config = StoreConfig("store")

    def _norm(name):
        return name.lower().strip().replace('++', 'plusplus').replace(' ', '').replace('-', '').replace('_', '')

    # Fetch packages list — group by software_name (multiple packages per software)
    packages_by_name = {}
    if config.store_api_url and config.store_api_keyAES32:
        try:
            pkg_list = _fetch_packages_list(config)
            for pkg in pkg_list.get('packages', []):
                pkg_name = pkg.get('software_name', '').lower()
                for key in [pkg_name, _norm(pkg_name)]:
                    if key not in packages_by_name:
                        packages_by_name[key] = []
                    packages_by_name[key].append(pkg)
        except Exception:
            pass

    packages_dir = os.path.join(config.packages_path, "sharing", "global")
    for item in data:
        # Match with packages.json by name (try multiple forms)
        soft_name = item.get('name', '').lower()
        pkgs = packages_by_name.get(soft_name) or packages_by_name.get(soft_name.replace(' ', '_')) or packages_by_name.get(_norm(soft_name)) or []

        # Check if ANY package exists locally
        found_pkg = None
        for pkg in pkgs:
            package_dir = os.path.join(packages_dir, pkg['uuid'])
            if os.path.isdir(package_dir):
                found_pkg = pkg
                break

        if found_pkg:
            item['package_uuid'] = found_pkg.get('uuid')
            item['package_exists'] = True
            item['deployed_at'] = 'synced'
        elif pkgs:
            item['package_uuid'] = pkgs[0].get('uuid')
            item['package_exists'] = False
            item['deployed_at'] = None
        else:
            item['package_exists'] = False
            item['deployed_at'] = None

    return data

def get_all_software(active_only=True, start=0, limit=0, sort="popular"):
    """Get all software from remote store API

    Pagination and sorting are delegated to the remote API. Pass start=0
    and limit=0 to fetch everything (no pagination).

    Returns:
        dict with 'total' count (full table) and 'data' list (current page)
    """
    params = {}
    if start: params['start'] = start
    if limit: params['limit'] = limit
    if sort and sort != 'popular': params['sort'] = sort

    result = _store_api_get('softwares', params)
    if not result or not result.get('success'):
        return {'total': 0, 'data': []}

    data = _enrich_with_local_packages(result.get('data', []))
    # Prefer 'total' (full COUNT) over 'count' (size of current page)
    total = result.get('total', result.get('count', len(data)))
    return {'total': total, 'data': data}

def get_software_by_id(software_id):
    """Get software by ID from remote store API"""
    result = _store_api_get('softwares', {'id': software_id})
    if not result or not result.get('success'):
        return None
    return result.get('data')

def get_filters():
    """Get distinct values for filters from remote store API

    Normalizes API response to simple string lists expected by the frontend.
    """
    empty = {'os': [], 'vendor': [], 'track': [], 'arch': [], 'category': []}
    result = _store_api_get('filters')
    if not result or not result.get('success'):
        return empty

    data = result.get('data', {})
    filters = {}
    # API returns objects {value, label} for os/tracks/archs, extract just values
    filters['os'] = [item['value'] if isinstance(item, dict) else item for item in data.get('os', [])]
    filters['vendor'] = [item if isinstance(item, str) else str(item) for item in data.get('vendors', data.get('vendor', []))]
    filters['track'] = [item['value'] if isinstance(item, dict) else item for item in data.get('tracks', data.get('track', []))]
    filters['arch'] = [item['value'] if isinstance(item, dict) else item for item in data.get('archs', data.get('arch', []))]
    filters['category'] = [item if isinstance(item, str) else str(item) for item in data.get('categories', data.get('category', []))]
    return filters

def search_software(filters=None, start=0, limit=0, sort="popular"):
    """Search software from remote store API

    Pagination and sorting are delegated to the remote API. Pass start=0
    and limit=0 to fetch everything (no pagination).

    Returns:
        dict with 'total' count (full result set) and 'data' list (current page)
    """
    config = StoreConfig("store")
    params = {}
    if filters:
        if filters.get('search'):
            params['search'] = filters['search']
        if filters.get('os'):
            params['os'] = filters['os']
        if filters.get('vendor'):
            params['vendor'] = filters['vendor']
        if filters.get('track'):
            params['track'] = filters['track']
        if filters.get('category'):
            params['category'] = filters['category']
    if start: params['start'] = start
    if limit: params['limit'] = limit
    if sort and sort != 'popular': params['sort'] = sort

    result = _store_api_get('softwares', params)
    if not result or not result.get('success'):
        return {'total': 0, 'data': []}

    data = _enrich_with_local_packages(result.get('data', []))
    total = result.get('total', result.get('count', len(data)))
    return {'total': total, 'data': data}

def get_pending_requests():
    """Get pending software requests - not available via API"""
    return []

def get_store_stats():
    """Get store statistics from remote store API"""
    result = _store_api_get('softwares')
    if not result or not result.get('success'):
        return {'total_software': 0, 'active_software': 0, 'total_downloads': 0, 'pending_requests': 0}
    return {
        'total_software': result.get('count', 0),
        'active_software': result.get('count', 0),
        'total_downloads': 0,
        'pending_requests': 0
    }

# ============================================
# XMLRPC functions for subscriptions
# ============================================

def get_store_config(key=None):
    """Get store configuration status"""
    config = StoreConfig("store")
    config_dict = {
        'store_api_url': config.store_api_url or '',
        'auth_uuid': config.auth_uuid or '',
        'configured': bool(config.store_api_url and config.store_api_keyAES32),
    }
    if key:
        return config_dict.get(key, '')
    return config_dict

def get_auth_uuid():
    """Return the auth UUID derived from the AES key. Pas configuré : calculé."""
    config = StoreConfig("store")
    return config.auth_uuid or ""

def get_contract_status():
    """Vérifie en temps réel auprès du store API que le client est autorisé.

    Calque le pattern du module security (get_contract_status). Renvoie un
    dict avec :
      - configured (bool) : ini renseigné (URL + keyAES32)
      - has_access (bool) : le serveur store confirme l'accès
      - reason (str)      : 'active', 'client_inactive', 'unknown_client',
                            'decrypt_failed', 'token_expired',
                            'service_unreachable', 'not_configured'...
    """
    config = StoreConfig("store")

    if not config.store_api_url or not config.store_api_keyAES32:
        return {'configured': False, 'has_access': False, 'reason': 'not_configured'}

    url = config.store_api_url.rstrip('/') + '/access/status'
    headers = {'Accept': 'application/json', 'User-Agent': USER_AGENT}
    auth = _generate_auth_header(config)
    if auth:
        headers['Authorization'] = auth

    req = urllib.request.Request(url, headers=headers, method='GET')

    ssl_context = None
    if config.store_api_skip_ssl:
        ssl_context = ssl.create_default_context()
        ssl_context.check_hostname = False
        ssl_context.verify_mode = ssl.CERT_NONE

    try:
        with urllib.request.urlopen(req, timeout=config.store_api_timeout, context=ssl_context) as response:
            payload = json.loads(response.read().decode('utf-8'))
            return {
                'configured': True,
                'has_access': bool(payload.get('success')),
                'reason': payload.get('status', 'active')
            }
    except urllib.error.HTTPError as e:
        # 403 attendu quand le client n'est pas autorisé : on lit le body pour
        # récupérer la raison fine renvoyée par l'API.
        try:
            payload = json.loads(e.read().decode('utf-8'))
            return {
                'configured': True,
                'has_access': False,
                'reason': payload.get('reason', f'http_{e.code}')
            }
        except Exception:
            return {
                'configured': True,
                'has_access': False,
                'reason': f'http_{e.code}'
            }
    except Exception as e:
        logger.warning(f"Store access status check failed: {e}")
        return {
            'configured': True,
            'has_access': False,
            'reason': 'service_unreachable'
        }

def get_client_info():
    """Return current client info from store API"""
    result = _store_api_get('client')
    if not result or not result.get('success'):
        return None
    return result.get('data')

def get_client_subscriptions():
    """Return list of subscribed software IDs from store API."""
    result = _store_api_get('subscriptions')
    if not result or not result.get('success'):
        return []
    return result.get('data', [])

def save_subscriptions(software_ids):
    """Save client subscriptions via store API

    Args:
        software_ids: list of software IDs to subscribe to
    """
    config = StoreConfig("store")
    if not config.store_api_keyAES32:
        return {'success': False, 'error': 'API token not configured'}

    # Build subscriptions with configured langs
    langs = [l.strip() for l in config.lang.split(',') if l.strip()] or ['multi']
    subs = []
    for sid in software_ids:
        for lang in langs:
            subs.append({'software_id': int(sid), 'lang': lang})
    result = _store_api_post('subscriptions', {'subscriptions': subs})
    if not result:
        return {'success': False, 'error': 'Failed to contact store API'}

    if not result.get('success'):
        return result

    # Sync packages in background thread
    if config.store_api_url and config.store_api_keyAES32:
        from threading import Thread
        def _bg_sync():
            try:
                logger.info("Syncing packages from store (background)...")
                sync_result = sync_packages()
                if sync_result.get('success'):
                    logger.info(f"Package sync completed: {sync_result.get('synced', 0)} synced")
                else:
                    logger.warning(f"Package sync had errors: {sync_result.get('errors')}")
            except Exception as e:
                logger.error(f"Package sync failed: {e}")
        Thread(target=_bg_sync, daemon=True).start()
        result['sync'] = {'status': 'started', 'message': 'Package sync started in background'}

    return result

def sync_packages_async():
    """Lance sync_packages() dans un thread de fond et rend la main immédiatement.

    Le téléchargement des paquets peut être long (plusieurs Go) : on évite ainsi
    de bloquer la requête web. L'avancement se reflète dans le catalogue
    (badges package_exists/deployed_at) au prochain rafraîchissement.
    """
    from threading import Thread

    def _bg():
        try:
            res = sync_packages()
            logger.info(f"Background sync done: synced={res.get('synced')}, errors={res.get('errors')}")
        except Exception as e:
            logger.error(f"Background sync_packages failed: {e}")

    Thread(target=_bg, daemon=True).start()
    return {'success': True, 'status': 'started'}

def get_subscribers_for_software(software_id):
    """Return clients subscribed to a software - not available via client API"""
    return []

# ============================================
# Package sync functions (PULL mode)
# ============================================

def sync_packages():
    """
    Sync packages based on current subscriptions.
    Fetches the catalog from store API, the packages list from packages API,
    and downloads packages for subscribed software.

    Returns:
        dict with success status, synced count, and any errors
    """
    # One sync at a time in the process (scheduled, "Sync Now", after subscriptions)
    if not _sync_lock.acquire(blocking=False):
        logger.info("Store package sync already running, skipped")
        return {'success': True, 'synced': 0, 'message': 'Sync already running'}
    try:
        return _sync_packages()
    finally:
        _sync_lock.release()

def _sync_packages():
    config = StoreConfig("store")
    logger = logging.getLogger()

    # Validate configuration
    if not config.store_api_url:
        return {'success': False, 'error': 'store_api url not configured in store.ini'}
    if not config.store_api_keyAES32:
        return {'success': False, 'error': 'store_api api_token not configured in store.ini'}

    # 1. Get subscribed software IDs
    subs_raw = get_client_subscriptions()
    if not subs_raw:
        logger.info("No subscriptions found, cleaning up all store packages")
        # No subscriptions — cleanup all store packages
        try:
            available_packages = _fetch_packages_list(config)
            all_store_uuids = {pkg['uuid'] for pkg in available_packages.get('packages', [])}
            removed, removed_packages = _cleanup_unsubscribed_packages(config, set(), all_store_uuids)
            if removed > 0:
                logger.info(f"Cleaned up {removed} store packages: {removed_packages}")
                _regenerate_packages(config)
        except Exception as e:
            logger.error(f"Cleanup failed: {e}")
        return {'success': True, 'synced': 0, 'removed': removed if 'removed' in dir() else 0, 'message': 'No subscriptions'}

    # Extract IDs
    if isinstance(subs_raw, dict) and 'data' in subs_raw:
        subscribed_ids = subs_raw.get('data', [])
    else:
        subscribed_ids = subs_raw if isinstance(subs_raw, list) else []

    # Get configured langs (can be comma-separated: "fr_FR,es_ES")
    client_langs = [l.strip() for l in config.lang.split(',') if l.strip()]
    if not client_langs:
        client_langs = ['multi']

    # 2. Get catalog to map software_id -> software_name
    catalog = _store_api_get('softwares')
    if not catalog or not catalog.get('success'):
        return {'success': False, 'error': 'Failed to fetch catalog'}

    # Normalize name for matching
    def _normalize(name):
        n = name.lower().strip()
        n = n.replace('++', 'plusplus').replace(' ', '').replace('-', '').replace('_', '')
        return n

    # Build name lookup — track which are multilingual
    subscribed_names = set()
    subscribed_multilingual = set()  # normalized names of multilingual software
    subscribed_any_lang = set()  # softs sans version dans la langue du client -> on livre la langue dispo
    for soft in catalog.get('data', []):
        if soft.get('id') in subscribed_ids:
            name = soft.get('name', '')
            subscribed_names.add(name.lower())
            subscribed_names.add(name.lower().replace(' ', '_'))
            subscribed_names.add(_normalize(name))
            if soft.get('is_multilingual'):
                subscribed_multilingual.add(_normalize(name))
            else:
                soft_langs = soft.get('languages') or []
                if isinstance(soft_langs, str):
                    soft_langs = [l.strip() for l in soft_langs.split(',') if l.strip()]
                # Aucune langue du client n'est disponible : le soft n'existe que dans
                # sa langue native -> on la livre quand même (un abonnement doit livrer qqch).
                if 'multi' not in client_langs and not any(cl in soft_langs for cl in client_langs):
                    subscribed_any_lang.add(_normalize(name))

    logger.info(f"Subscribed to {len(subscribed_ids)} software, langs={client_langs}")

    # 3. Fetch available packages
    try:
        available_packages = _fetch_packages_list(config)
    except Exception as e:
        logger.error(f"Failed to fetch packages list: {e}")
        return {'success': False, 'error': f'Failed to fetch packages list: {e}'}

    # 4. Filter packages matching subscribed software AND client lang
    packages_to_sync = []
    for pkg in available_packages.get('packages', []):
        pkg_name = pkg.get('software_name', '').lower()
        pkg_display_name = pkg.get('name', '')

        if pkg_name not in subscribed_names and pkg_name.replace('_', ' ') not in subscribed_names and _normalize(pkg_name) not in subscribed_names:
            continue

        # Check lang filter
        # 1. If client wants all langs ("multi"), take everything
        # 2. If software is multilingual in catalog, take it regardless of lang in name
        # 3. If package name contains a configured lang, take it
        # 4. If package name has no lang hint, it's multilingual, take it
        pkg_normalized = _normalize(pkg_name)
        if 'multi' in client_langs:
            packages_to_sync.append(pkg)
        elif pkg_normalized in subscribed_multilingual:
            packages_to_sync.append(pkg)
        elif pkg_normalized in subscribed_any_lang:
            # pas de version dans la langue du client -> on prend la langue disponible
            packages_to_sync.append(pkg)
        else:
            lang_match = False
            for lang in client_langs:
                if '(' + lang + ')' in pkg_display_name or '(' + lang.replace('_', '-') + ')' in pkg_display_name:
                    lang_match = True
                    break
            if lang_match:
                packages_to_sync.append(pkg)
            elif not any(l in pkg_display_name for l in ['(fr_FR)', '(en_US)', '(es_ES)', '(de_DE)', '(it_IT)']):
                packages_to_sync.append(pkg)

    if not packages_to_sync:
        logger.info("No packages available for subscribed software")
        return {'success': True, 'synced': 0, 'message': 'No packages available'}

    logger.info(f"Syncing {len(packages_to_sync)} packages")

    synced = 0
    errors = []
    packages_dir = config.packages_path
    synced_uuids = set()
    synced_packages = []

    # 5. Download each package
    for pkg in packages_to_sync:
        uuid = pkg['uuid']
        name = pkg.get('name', pkg.get('software_name', 'unknown'))
        local_path = os.path.join(packages_dir, "sharing", "global", uuid)
        synced_uuids.add(uuid)

        try:
            result = _download_package(config, pkg, local_path)
            if result['success']:
                conf_exists = os.path.exists(os.path.join(local_path, 'conf.json'))
                xmppdeploy_exists = os.path.exists(os.path.join(local_path, 'xmppdeploy.json'))

                if conf_exists and xmppdeploy_exists:
                    synced += 1
                    logger.info(f"Synced package {uuid} ({name})")
                    synced_packages.append((uuid, name, local_path, result['version_changed']))
                else:
                    errors.append(f"{uuid}: Package files missing after download")
            else:
                errors.append(f"{uuid}: {result.get('error', 'Unknown error')}")
        except Exception as e:
            errors.append(f"{uuid}: {e}")
            logger.error(f"Failed to sync package {uuid}: {e}")

    # 6. Cleanup: only remove store packages that are no longer subscribed
    # Build set of ALL store package UUIDs (from packages.json)
    all_store_uuids = {pkg['uuid'] for pkg in available_packages.get('packages', [])}
    removed = 0
    removed_packages = []
    try:
        removed, removed_packages = _cleanup_unsubscribed_packages(config, synced_uuids, all_store_uuids)
        if removed > 0:
            logger.info(f"Cleaned up {removed} unsubscribed packages: {removed_packages}")
    except Exception as e:
        logger.error(f"Failed to cleanup unsubscribed packages: {e}")
        errors.append(f"Cleanup failed: {e}")

    # 7. Regenerate Medulla package database
    if synced > 0 or removed > 0:
        try:
            _regenerate_packages(config)
            logger.info("Package database regenerated successfully")
        except Exception as e:
            logger.error(f"Failed to regenerate package database: {e}")
            errors.append(f"Regeneration failed: {e}")

    # 8. Convergences follow the software name and version of the package
    for uuid, name, local_path, version_changed in synced_packages:
        _update_convergence_groups(uuid, name, local_path, version_changed)

    return {
        'success': len(errors) == 0,
        'synced': synced,
        'removed': removed,
        'removed_packages': removed_packages if removed_packages else None,
        'total_subscribed': len(packages_to_sync),
        'errors': errors if errors else None
    }

def _fetch_packages_list(config):
    """Fetch the packages list from packages API"""
    url = config.store_api_url.rstrip('/') + '/packages'

    headers = {'Accept': 'application/json', 'User-Agent': USER_AGENT}
    auth = _generate_auth_header(config)
    if auth:
        headers['Authorization'] = auth

    req = urllib.request.Request(url, headers=headers, method='GET')

    ssl_context = None
    if config.store_api_skip_ssl:
        ssl_context = ssl.create_default_context()
        ssl_context.check_hostname = False
        ssl_context.verify_mode = ssl.CERT_NONE

    with urllib.request.urlopen(req, timeout=config.store_api_timeout, context=ssl_context) as response:
        return json.loads(response.read().decode('utf-8'))

def _file_sha256(path):
    digest = hashlib.sha256()
    with open(path, 'rb') as f:
        while True:
            block = f.read(1024 * 1024)
            if not block:
                break
            digest.update(block)
    return digest.hexdigest()

def _download_package(config, remote_pkg, local_path):
    """Download all files for a package from packages API"""
    logger = logging.getLogger()

    # Create local directory
    os.makedirs(local_path, exist_ok=True)

    files = remote_pkg.get('files', [])
    path = remote_pkg.get('path', '')

    if not files:
        return {'success': False, 'error': 'No files in package'}

    # File names come from the remote server: never write or delete outside local_path
    for filename in files:
        if (not isinstance(filename, str) or filename in ('', '.', '..')
                or os.path.basename(filename) != filename):
            return {'success': False, 'error': f'Invalid file name in package: {filename!r}'}

    base_url = config.store_api_url.rstrip('/')

    ssl_context = None
    if config.store_api_skip_ssl:
        ssl_context = ssl.create_default_context()
        ssl_context.check_hostname = False
        ssl_context.verify_mode = ssl.CERT_NONE

    def _open_remote(filename):
        file_url = f"{base_url}/packages/download?path={urllib.parse.quote(path + '/' + filename)}"
        headers = {'User-Agent': USER_AGENT}
        auth = _generate_auth_header(config)
        if auth:
            headers['Authorization'] = auth
        req = urllib.request.Request(file_url, headers=headers, method='GET')
        return urllib.request.urlopen(req, timeout=config.store_api_timeout, context=ssl_context)

    descriptors = ('conf.json', 'xmppdeploy.json')

    # Local version, read before conf.json gets replaced
    local_version = None
    try:
        with open(os.path.join(local_path, 'conf.json'), 'r', encoding='utf-8') as f:
            local_version = json.load(f).get('version')
    except (OSError, ValueError, AttributeError):
        pass
    version_changed = local_version is None or str(local_version) != str(remote_pkg.get('version'))

    # Descriptors last: if an installer fails, the local version stays the old one
    ordered = [f for f in files if f not in descriptors] + [f for f in files if f in descriptors]

    # Installer checksum, when the Store provides it
    installer = remote_pkg.get('installer')
    installer_sha256 = remote_pkg.get('sha256')
    if (isinstance(installer_sha256, str) and len(installer_sha256) == 64
            and all(c in '0123456789abcdef' for c in installer_sha256.lower())):
        installer_sha256 = installer_sha256.lower()
    else:
        installer_sha256 = None

    for filename in ordered:
        local_file = os.path.join(local_path, filename)
        part_file = local_file + '.part'
        replaced = filename not in descriptors and os.path.isfile(local_file)
        checksum = installer_sha256 if installer and filename == installer else None

        try:
            if checksum:
                if replaced and _file_sha256(local_file) == checksum:
                    logger.debug(f"Keeping {filename}, same checksum")
                    continue
            elif (replaced and not version_changed and os.path.getsize(local_file) > 0
                  and (not installer or filename == installer)):
                logger.debug(f"Keeping {filename}, same version")
                continue

            logger.debug(f"Downloading {filename}")
            digest = hashlib.sha256()
            with _open_remote(filename) as response, open(part_file, 'wb') as f:
                while True:
                    block = response.read(1024 * 1024)
                    if not block:
                        break
                    f.write(block)
                    digest.update(block)

            if checksum and digest.hexdigest() != checksum:
                return {'success': False, 'error': f'Failed to download {filename}: checksum mismatch'}
            os.replace(part_file, local_file)
        except urllib.error.HTTPError as e:
            return {'success': False, 'error': f'Failed to download {filename}: HTTP {e.code}'}
        except Exception as e:
            return {'success': False, 'error': f'Failed to download {filename}: {e}'}
        finally:
            if os.path.exists(part_file):
                os.remove(part_file)

        if replaced and (not installer or filename == installer):
            logger.info(f"Replaced {filename} in {local_path}")

    # Remove files the Store no longer lists (old installer with a versioned name)
    expected_files = set(files) | set(descriptors)
    with os.scandir(local_path) as entries:
        obsolete = [e.path for e in entries
                    if e.name not in expected_files and e.is_file(follow_symlinks=False)]
    for obsolete_file in obsolete:
        try:
            os.remove(obsolete_file)
            logger.info(f"Removed obsolete file {obsolete_file}")
        except OSError as e:
            logger.warning(f"Could not remove obsolete file {obsolete_file}: {e}")

    return {'success': True, 'version_changed': version_changed}

def _update_convergence_groups(uuid, name, local_path, reschedule):
    """Set the convergences of a package on the software of its conf.json"""
    try:
        from mmc.plugins.dyngroup.database import DyngroupDatabase
        from mmc.plugins.msc import convergence_reschedule_one

        with open(os.path.join(local_path, 'conf.json'), 'r', encoding='utf-8') as f:
            conf = json.load(f)
        queries = conf['inventory']['queries']
        # The installer completes the vendor and the name (version, arch, lang):
        # both are matched as contained, the version stays exact.
        vendor, software = (f"*{value}*" if isinstance(value, str) and value else value
                            for value in (queries['Qvendor'], queries['Qsoftware']))
        updated = DyngroupDatabase().update_convergence_groups_request(
            uuid, vendor, software, queries['Qversion'])
        if updated:
            logger.info(f"Package {name} now in version {conf.get('version')}: "
                        f"{updated} convergence groups updated")
        # A new version is deployed at once; a new convergence has just been.
        if updated and reschedule:
            for command in DyngroupDatabase().get_active_convergence_commands(uuid):
                convergence_reschedule_one(command['cmd_id'])
    except Exception as e:
        logger.warning(f"Could not update the convergence groups of package {uuid} ({name}): {e}")

def _cleanup_unsubscribed_packages(config, subscribed_uuids, store_uuids):
    """
    Remove store packages that are no longer subscribed.
    Only removes packages whose UUID is known to the store (in packages.json).
    Non-store packages (created manually, from other sources) are never touched.

    Args:
        config: StoreConfig instance
        subscribed_uuids: set of package UUIDs currently subscribed
        store_uuids: set of ALL package UUIDs from the store (packages.json)

    Returns:
        tuple: (count of removed packages, list of removed UUIDs)
    """
    logger = logging.getLogger()

    packages_dir = os.path.join(config.packages_path, "sharing", "global")

    if not os.path.isdir(packages_dir):
        return 0, []

    removed = 0
    removed_packages = []

    for entry in os.listdir(packages_dir):
        entry_path = os.path.join(packages_dir, entry)

        if not os.path.isdir(entry_path):
            continue

        # Only touch packages that come from the store
        if entry not in store_uuids:
            continue

        # Skip if still subscribed
        if entry in subscribed_uuids:
            continue

        # Remove unsubscribed store package
        try:
            shutil.rmtree(entry_path)
            removed += 1
            removed_packages.append(entry)
            logger.info(f"Removed unsubscribed store package: {entry}")
        except Exception as e:
            logger.error(f"Failed to remove package {entry}: {e}")

    return removed, removed_packages

def _regenerate_packages(config):
    """Run pulse2-generation_package.py to register packages in Medulla"""
    import configparser

    script = config.generate_package_script

    if not os.path.exists(script):
        raise Exception(f"Generate package script not found: {script}")

    # Read pkgs database password from config
    pkgs_config = configparser.ConfigParser()
    pkgs_config.read(['/etc/mmc/plugins/pkgs.ini', '/etc/mmc/plugins/pkgs.ini.local'])

    db_user = pkgs_config.get('database', 'dbuser', fallback='mmc')
    db_pass = pkgs_config.get('database', 'dbpasswd', fallback='mmc')
    db_host = pkgs_config.get('database', 'dbhost', fallback='localhost')
    db_port = pkgs_config.get('database', 'dbport', fallback='3306')

    # Run the script with appropriate flags and credentials
    # -r: report, -l: linkcreate, -g: regeneratetable
    # -u: user, -p: password, -H: host, -P: port
    cmd = [script, '-r', '-l', '-g', '-u', db_user, '-p', db_pass, '-H', db_host, '-P', db_port]

    result = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        timeout=300
    )

    if result.returncode != 0:
        raise Exception(f"Script failed with code {result.returncode}: {result.stderr}")

def create_software_request(software_name, os, requester_name, requester_email, message=""):
    """Create a new software request via store API"""
    result = _store_api_post('requests', {
        'software_name': software_name,
        'os': os or '',
        'requester_name': requester_name,
        'requester_email': requester_email,
        'message': message or ''
    })
    if not result:
        result = {'success': False, 'error': 'Failed to contact store API'}

    return result
