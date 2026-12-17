# -*- coding: utf-8; -*-
# SPDX-FileCopyrightText: 2024-2025 Medulla, http://www.medulla-tech.io
# SPDX-License-Identifier: GPL-3.0-or-later

from collections import Counter
from contextlib import contextmanager
from itertools import islice
from sqlalchemy import create_engine, MetaData, desc, text, bindparam
from sqlalchemy.exc import DBAPIError, IntegrityError
from datetime import datetime
from mmc.database.database_helper import DatabaseHelper
from pulse2.database.security.schema import Cve, SoftwareCve, Scan
from pulse2.managers.group import ComputerGroupManager
import logging
import os
import re
from mmc.database.sqlalchemy_session import bind_metadata

logger = logging.getLogger()


SEVERITIES = ['None', 'Low', 'Medium', 'High', 'Critical']

# GLPI OS of computers `c`, shared with the scanner so that inventory and display match.
OS_JOINS = """
    LEFT JOIN glpi_items_operatingsystems ios
        ON ios.items_id = c.id AND ios.itemtype = 'Computer' AND ios.is_deleted = 0
    LEFT JOIN glpi_operatingsystems os ON os.id = ios.operatingsystems_id
    LEFT JOIN glpi_operatingsystemversions osv ON osv.id = ios.operatingsystemversions_id
    LEFT JOIN glpi_operatingsystemkernelversions osk ON osk.id = ios.operatingsystemkernelversions_id
    LEFT JOIN glpi_operatingsystemservicepacks ossp ON ossp.id = ios.operatingsystemservicepacks_id"""
OS_LABEL = "CONCAT_WS(' ', os.name, osv.name)"
# Full Windows 10/11 build ('10.0.19045' + '19045.6466' -> '10.0.19045.6466'), NULL otherwise.
OS_BUILD = ("CASE WHEN LEFT(osk.name, 5) = '10.0.' AND ossp.name REGEXP '^[0-9]+[.][0-9]+$' "
            "THEN CONCAT('10.0.', ossp.name) END")
PLATFORMS = {
    'windows': "os.name LIKE '%windows%'",
    'linux': ("os.name <> '' AND os.name NOT LIKE '%windows%' "
              "AND os.name NOT LIKE '%mac%' AND os.name NOT LIKE '%darwin%'"),
    'macos': "(os.name LIKE '%mac%' OR os.name LIKE '%darwin%')",
}


def _get_glpi_database():
    """GLPI database instance (glpi credentials), or None if not available."""
    try:
        from mmc.plugins.glpi.database import Glpi
        glpi = Glpi()
        if not glpi.is_activated:  # outside mmc-agent: a scan run by the relay
            glpi.activate()
        if glpi.is_activated:
            return glpi.database
        return None
    except Exception as e:
        logger.warning(f"Could not get GLPI database connection: {e}")
        return None


def _run(conn, sql, **params):
    """Execute sql; list/set/tuple params are expanded (`IN :param`)."""
    params = {k: list(v) if isinstance(v, (set, tuple)) else v for k, v in params.items()}
    lists = [bindparam(k, expanding=True) for k, v in params.items() if isinstance(v, list)]
    return conn.execute(text(sql).bindparams(*lists), params)


def _glpi_connect():
    glpi_db = _get_glpi_database()
    if not glpi_db:
        raise Exception("GLPI database not available")
    return glpi_db.db.connect()


def _glpi(sql, **params):
    with _glpi_connect() as conn:
        return _run(conn, sql, **params).fetchall()


def _glpi_rows(sql, **params):
    """Rows of a large GLPI query, read as they come instead of being loaded at once."""
    with _glpi_connect() as conn:
        yield from _run(conn.execution_options(stream_results=True), sql, **params)


def _glpi_names(sql, names, **params):
    return {r[0] for r in _glpi(sql, names=names, **params)} if names else set()


def _computers_where(entity_ids=None, machine_ids=None, excluded=None, hostname='', platform=''):
    """WHERE clause on active GLPI computers `c`; entity_ids/machine_ids: None = all, [] = none."""
    sql = "c.is_deleted = 0 AND c.is_template = 0"
    params = {}
    if machine_ids is not None:
        sql += " AND c.id IN :machine_ids"
        params['machine_ids'] = machine_ids
    if entity_ids is not None:
        sql += " AND c.entities_id IN :entity_ids"
        params['entity_ids'] = entity_ids
    if excluded:
        sql += " AND c.id NOT IN :excluded_machines"
        params['excluded_machines'] = [int(m) for m in excluded]
    if hostname:
        sql += " AND c.name LIKE :hostname"
        params['hostname'] = f"%{hostname}%"
    if platform in PLATFORMS:
        sql += f" AND c.id IN (SELECT c.id FROM glpi_computers c {OS_JOINS} WHERE {PLATFORMS[platform]})"
    return sql, params


def _scope(policy, entity_ids=None, platform='', **computers):
    """_computers_where arguments for the machines in scope of a read."""
    return {'entity_ids': entity_ids, 'excluded': (policy or {}).get('excluded_machines_ids'),
            'platform': platform, **computers}


# Up to this share of the CVEs, their links are read through the CVE index instead of all links.
MAX_CVE_SHARE_BY_INDEX = 0.1
# The ids grouped in one string are never truncated; a long IN list turned into a subquery would lose the order
# of the index, hence a sort of the rows
GROUPED = "SET STATEMENT group_concat_max_len = 4294967295, in_predicate_conversion_threshold = 0 FOR"
EXACT = "utf8mb4_nopad_bin"


def _links_where(policy, where='', **params):
    """WHERE clause on software_cves `sc` of the links kept by the display policies, plus where."""
    policy = policy or {}
    sql = "1=1"
    if policy.get('excluded_names'):
        sql += " AND sc.software_name NOT IN :excluded_names"
        params['excluded_names'] = policy['excluded_names']
    if not policy.get('show_unfixed'):
        sql += " AND (sc.fix_available IS NULL OR sc.fix_available = 1)"
    return f"{sql} {where}", params


GROUP_IS_DYNAMIC = "COALESCE(LENGTH(g.query), 0) > 0"


def _groups_where(login):
    """Machine groups `g` visible to login (owned or shared), all when login is None.
    type 0 only: 1 = imaging profiles, 2 = deployment convergence (deploy-/done-)."""
    sql = "g.type = 0 AND g.name NOT LIKE 'PULSE_INTERNAL%'"
    if login is None:
        return sql, {}
    return sql + """ AND (g.FK_users IN (SELECT id FROM dyngroup.Users WHERE login = :login)
        OR g.id IN (SELECT sg.FK_groups FROM dyngroup.ShareGroup sg
                    JOIN dyngroup.Users u ON u.id = sg.FK_users WHERE u.login = :login))""", {'login': login}


def _uuid_to_id(uuid):
    try:
        return int(uuid[4:]) if uuid and uuid.startswith('UUID') else None
    except ValueError:
        return None


def _min_severities(min_severity):
    """Severities >= min_severity, None when there is no filter."""
    if min_severity in SEVERITIES[1:]:
        return SEVERITIES[SEVERITIES.index(min_severity):]
    return None


def _cvss(value):
    return str(round(float(value or 0), 1))


def _date(value):
    return value.isoformat() if value else None


def _fix(values):
    """Fix status of a CVE over its links: False (one has no fix) > None (unknown) > True."""
    if 0 in values:
        return False
    return None if None in values else True


# Platform of a machine as known to the links: '' when GLPI does not tell
MACHINE_PLATFORMS = ('', *PLATFORMS)


def _targets(target_platform, platform):
    """Whether a link concerns the machines of platform. target_platform: families the CVE is limited to
    ('android,ios'), None for all; a machine of unknown platform keeps every link."""
    return not target_platform or not platform or platform in target_platform.split(',')


def _installed(link, keys):
    """Whether the software version of a link is among keys (GLPI name, version, platform) on a platform the
    link concerns."""
    return any((link.glpi_software_name, link.software_version, platform) in keys
               and _targets(link.target_platform, platform) for platform in MACHINE_PLATFORMS)


def _is_kernel(source_package, name):
    """Kernel image of a Linux distribution, as CVE Central defines it."""
    return (source_package or '').startswith('linux') and source_package != 'linux-firmware' \
        and name.startswith('linux-image-')


def _dpkg_key(version):
    """Sort key of a Debian package version ('1:6.1.90-1~bpo12+1'), ordered as dpkg does: epoch, upstream,
    revision; '~' sorts before the end, letters before the other signs."""
    epoch, _, rest = version.rpartition(':')
    upstream, dash, revision = rest.rpartition('-')
    if not dash:
        upstream, revision = rest, '0'

    def part(value):
        chunks = [(tuple(-1 if c == '~' else ord(c) + (0 if c.isalpha() else 256) for c in signs) + (0,),
                   int(digits or 0)) for signs, digits in re.findall(r'(\D*)(\d*)', value) if signs or digits]
        return chunks + [((0,), 0)]
    return int(epoch) if epoch.isdigit() else 0, part(upstream), part(revision)


PRIORITY = ('exploited', 'max_cvss', 'critical', 'high', 'total_cves')


def _stats(cve_pks, info):
    """Counters of a set of cves.id; info: cves.id -> (severity, cvss, exploited)."""
    severities = Counter(info[pk][0] for pk in cve_pks)
    return {
        'total_cves': len(cve_pks),
        'critical': severities['Critical'],
        'high': severities['High'],
        'medium': severities['Medium'],
        'low': severities['Low'],
        'exploited': sum(1 for pk in cve_pks if info[pk][2]),
        'max_cvss': _cvss(max((info[pk][1] for pk in cve_pks), default=0.0))
    }


COUNTERS = list(_stats(set(), {}))
# Counters stored for the exploited CVEs only: their total is `exploited`
EXPLOITED_COUNTERS = {name: f"exploited_{name}" for name in COUNTERS if name not in ('total_cves', 'exploited')}


def _stored_counters(exploited_only, alias):
    """(SELECT list, ORDER BY list) of the counters stored in table alias, highest risk first; the ones of the
    exploited CVEs when exploited_only."""
    column = {name: f"{alias}.{name}" for name in COUNTERS}
    if exploited_only:
        column = {name: f"{alias}.{EXPLOITED_COUNTERS.get(name, 'exploited')}" for name in COUNTERS}
    return (', '.join(f"{column[name]} AS {name}" for name in COUNTERS),
            ', '.join(f"{column[name]} DESC" for name in PRIORITY))


def _counters(row):
    return {**{name: int(getattr(row, name) or 0) for name in COUNTERS}, 'max_cvss': _cvss(row.max_cvss)}


# The counters of _stats computed by the database over CVEs `c`
CVE_STATS = (f"COUNT(*) AS total_cves, {', '.join(f'SUM(c.severity = {s!r}) AS {s.lower()}' for s in SEVERITIES[:0:-1])}, "
             "SUM(c.exploited_since IS NOT NULL) AS exploited, MAX(c.cvss_score) AS max_cvss")


def _cves_where(policy=None, severity=None, exploited_only=False, filter_str=''):
    """WHERE clause on CVEs `c` kept by the display policies.

    severity: exact severity, replaces policy min_severity. filter_str: CVE id or description.
    """
    policy = policy or {}
    sql, params = "1=1", {}
    severities = [severity] if severity in SEVERITIES else _min_severities(policy.get('min_severity'))
    if severities:
        sql += " AND c.severity IN :severities"
        params['severities'] = severities
    if policy.get('excluded_cve_ids'):
        sql += " AND c.cve_id NOT IN :excluded_cve_ids"
        params['excluded_cve_ids'] = policy['excluded_cve_ids']
    if int(policy.get('max_age_days') or 0) > 0:
        sql += " AND c.published_at >= CURDATE() - INTERVAL :max_age_days DAY"
        params['max_age_days'] = int(policy['max_age_days'])
    if int(policy.get('min_published_year') or 0) > 0:
        sql += " AND c.published_at >= :min_published"
        params['min_published'] = f"{int(policy['min_published_year'])}-01-01"
    if exploited_only:
        sql += " AND c.exploited_since IS NOT NULL"
    if filter_str:
        sql += " AND (c.cve_id LIKE :search OR c.description LIKE :search)"
        params['search'] = f"%{filter_str}%"
    return sql, params


def _policies_mark(policy):
    """What the stored counters were computed for: the display policies, and the day when they keep the CVEs
    by age."""
    import hashlib
    import json
    day = datetime.now().date().isoformat() if int((policy or {}).get('max_age_days') or 0) > 0 else ''
    return hashlib.md5(json.dumps([policy, day], sort_keys=True).encode()).hexdigest()


class SecurityDatabase(DatabaseHelper):
    """
    Singleton Class to query the security database.
    """
    is_activated = False
    session = None
    _instance = None
    _db = None
    _config = None
    _metadata = None

    def __new__(cls, *args, **kwargs):
        """Ensure singleton pattern - return same instance"""
        if cls._instance is None:
            cls._instance = super(SecurityDatabase, cls).__new__(cls)
        return cls._instance

    def db_check(self):
        self.my_name = "security"
        self.configfile = "security.ini"
        return DatabaseHelper.db_check(self)

    @property
    def db(self):
        return SecurityDatabase._db

    @db.setter
    def db(self, value):
        SecurityDatabase._db = value

    @property
    def config(self):
        return SecurityDatabase._config

    @config.setter
    def config(self, value):
        SecurityDatabase._config = value

    @property
    def metadata(self):
        return SecurityDatabase._metadata

    @metadata.setter
    def metadata(self, value):
        SecurityDatabase._metadata = value

    def activate(self, config):
        if SecurityDatabase.is_activated:
            return None
        self.config = config
        self.db = create_engine(
            self.makeConnectionPath(),
            # Tables are utf8mb4: a software name can hold 4-byte characters
            connect_args={'charset': 'utf8mb4'},
            pool_recycle=self.config.dbpoolrecycle,
            pool_size=self.config.dbpoolsize
        )
        if not self.db_check():
            return False
        self.metadata = MetaData()
        bind_metadata(self.metadata, self.db)

        # Import schema Base and bind it to the engine
        from pulse2.database.security.schema import Base as SchemaBase
        bind_metadata(SchemaBase.metadata, self.db)

        if not self.initMappersCatchException():
            self.session = None
            return False
        self.metadata.create_all(self.db)
        SecurityDatabase.is_activated = True
        return True

    def initMappers(self):
        """Initialize all SQLalchemy mappers needed for the database"""
        return

    def getDbConnection(self):
        NB_DB_CONN_TRY = 2
        ret = None
        for _ in range(NB_DB_CONN_TRY):
            try:
                ret = self.db.connect()
            except DBAPIError as e:
                logger.error(e)
            except Exception as e:
                logger.error(e)
            if ret:
                break
        if not ret:
            raise Exception("Database security connection error")
        return ret


    # =========================================================================
    # CVE <-> GLPI matching on (GLPI name, version)
    # =========================================================================
    def _cves(self, session, policy=None, severity=None, exploited_only=False, filter_str=''):
        """cves.id -> (severity, cvss, exploited) of the CVEs kept by the display policies (see _cves_where)."""
        where, params = _cves_where(policy, severity, exploited_only, filter_str)
        return {r.id: (r.severity, float(r.cvss_score or 0), r.exploited_since is not None)
                for r in _run(session, f"SELECT c.id, c.severity, c.cvss_score, c.exploited_since FROM cves c "
                                       f"WHERE {where}", **params)}

    def _link_rows(self, session, policy, where='', **params):
        """software_cves rows kept by the display policies, plus where."""
        where, params = _links_where(policy, where, **params)
        return _run(session, f"""
            SELECT sc.cve_id, sc.fix_available, sc.software_name, sc.software_version, sc.glpi_software_name,
                   sc.target_platform
            FROM software_cves sc
            WHERE {where}""", **params).fetchall()

    def _links(self, session, policy, info, keys=None):
        """(GLPI name, version, platform) -> set(cves.id) of the links kept by the display policies, among the
        CVEs of info. A CVE limited to some platforms (target_platform) is only under those, and under ''.

        keys: only these (GLPI name, version, platform).
        The links are grouped by the database, one row per software version instead of one per link.
        """
        if not info or (keys is not None and not keys):
            return {}
        where, params = '', {}
        if keys is not None:
            where += " AND (sc.glpi_software_name, sc.software_version) IN :keys"
            params['keys'] = {key[:2] for key in keys}
        if len(info) <= MAX_CVE_SHARE_BY_INDEX * session.execute(text("SELECT COUNT(*) FROM cves")).scalar():
            where += " AND sc.cve_id IN :cve_pks"
            params['cve_pks'] = list(info)
        # The collation groups values that Python tells apart (case, trailing spaces): those are read link by link
        exact = "CRC32(sc.glpi_software_name) ^ CRC32(sc.software_version)"
        grouped_where, grouped_params = _links_where(policy, where, **params)
        rows = _run(session, f"""
            {GROUPED}
            SELECT sc.glpi_software_name, sc.software_version,
                   BIT_OR({exact}) <> BIT_AND({exact}) AS mixed, GROUP_CONCAT(sc.cve_id) AS cve_pks,
                   GROUP_CONCAT(CONCAT(sc.cve_id, '=', sc.target_platform) SEPARATOR ';') AS targeted
            FROM software_cves sc
            WHERE {grouped_where}
            GROUP BY sc.glpi_software_name, sc.software_version
            ORDER BY sc.glpi_software_name, sc.software_version""", **grouped_params)
        links, mixed_names, parsed = {}, set(), {}
        for r in rows:
            if r.mixed:
                mixed_names.add(r.glpi_software_name)
                continue
            lists = (r.cve_pks, r.targeted)
            if lists not in parsed:  # packages built from the same source share their lists
                cve_pks = info.keys() & map(int, r.cve_pks.split(','))
                targeted = [pair.split('=') for pair in (r.targeted or '').split(';') if pair]
                parsed[lists] = {platform: cve_pks - {int(pk) for pk, target in targeted if not _targets(target, platform)}
                                 if targeted else cve_pks for platform in MACHINE_PLATFORMS}
            for platform, cve_pks in parsed[lists].items():
                if cve_pks:
                    links[r.glpi_software_name, r.software_version, platform] = cve_pks
        if mixed_names:
            for r in self._link_rows(session, policy, f"{where} AND sc.glpi_software_name IN :mixed_names",
                                     mixed_names=mixed_names, **params):
                for platform in MACHINE_PLATFORMS:
                    if r.cve_id in info and _targets(r.target_platform, platform):
                        links.setdefault((r.glpi_software_name, r.software_version, platform), set()).add(r.cve_id)
        return links

    def _index(self, session, policy, severity=None, exploited_only=False, filter_str=''):
        """(GLPI name, version, platform) -> set(cves.id), and cves.id -> (severity, cvss, exploited)."""
        info = self._cves(session, policy, severity, exploited_only, filter_str)
        return self._links(session, policy, info), info

    @staticmethod
    def _names(by_key):
        return sorted({key[0] for key in by_key})

    @staticmethod
    def _inventory(names):
        """(GLPI name, version, machine id) of the software and Windows builds named names on the active
        computers, read from GLPI."""
        where, params = _computers_where()
        # Two queries rather than a UNION, which would hold the whole inventory in a temporary table
        yield from _glpi_rows(f"""
            SELECT s.name, sv.name, c.id
            FROM glpi_items_softwareversions isv
            JOIN glpi_softwareversions sv ON sv.id = isv.softwareversions_id
            JOIN glpi_softwares s ON s.id = sv.softwares_id
            JOIN glpi_computers c ON c.id = isv.items_id
            WHERE isv.itemtype = 'Computer' AND isv.is_deleted = 0 AND {where} AND s.name IN :names""",
                              names=names, **params)
        yield from _glpi_rows(f"""
            SELECT os.name, {OS_BUILD}, c.id
            FROM glpi_computers c {OS_JOINS}
            WHERE {OS_BUILD} IS NOT NULL AND {where} AND os.name IN :names""", names=names, **params)

    @staticmethod
    def _computer_ids(**computers):
        """Ids of the active GLPI computers matching _computers_where arguments."""
        if any(computers.get(name) is not None and not computers[name] for name in ('machine_ids', 'entity_ids')):
            return []
        where, params = _computers_where(**computers)
        return [r[0] for r in _glpi(f"SELECT c.id FROM glpi_computers c WHERE {where}", **params)]

    @staticmethod
    def _snapshot(session, machine_ids, names=None):
        """(GLPI name, version, platform) -> set(machine id) read from software_machines, among machine_ids
        (and names)."""
        if not machine_ids or (names is not None and not names):
            return {}
        params = {'machine_ids': machine_ids, **({} if names is None else {'names': names})}
        rows = _run(session, f"""
            {GROUPED}
            SELECT sm.glpi_software_name, sm.software_version, sm.platform,
                   GROUP_CONCAT(sm.machine_id) AS machine_ids
            FROM software_machines sm
            WHERE sm.machine_id IN :machine_ids{" AND sm.glpi_software_name IN :names" if names is not None else ""}
            GROUP BY sm.glpi_software_name, sm.software_version, sm.platform""", **params)
        return {(r.glpi_software_name, r.software_version, r.platform): set(map(int, r.machine_ids.split(',')))
                for r in rows}

    def _installs(self, session, policy, names=None, **computers):
        """(GLPI name, version, platform) -> set(machine id) of the vulnerable software on the active computers
        in scope.

        Who has what is the snapshot of the last scan; the computers are the ones of GLPI now.
        names restricts the read to these software names (None = all).
        """
        self._prepared(session, policy)
        return self._snapshot(session, self._computer_ids(**computers), names)

    # =========================================================================
    # Prepared views: written by the scan and the policies change, read by the lists
    # =========================================================================
    @staticmethod
    def _mark(session):
        """Mark of the display policies the views were prepared for, None if they never were."""
        return session.execute(text(
            "SELECT value FROM policies WHERE category = 'prepared' AND `key` = 'policies'")).scalar()

    def _prepared(self, session, policy):
        """Prepare the views first when they never were, or were for other display policies (or another day)."""
        if self._mark(session) != _policies_mark(policy):
            self._prepare(session, policy, False)

    @DatabaseHelper._sessionm
    def delete_machines_data(self, session, glpi_ids):
        """Forget the installs and the CVE counters of machines (GLPI ids).
        Returns the number of rows deleted."""
        glpi_ids = sorted({int(glpi_id) for glpi_id in glpi_ids or []})
        if not glpi_ids:
            return 0
        try:
            deleted = 0
            for sql in ("DELETE FROM software_machines WHERE machine_id IN :machine_ids",
                        "DELETE FROM machine_stats WHERE machine_id IN :machine_ids"):
                deleted += int(_run(session, sql, machine_ids=glpi_ids).rowcount or 0)
            session.commit()
            return deleted
        except Exception:
            session.rollback()
            raise

    @DatabaseHelper._sessionm
    def prepare_views(self, session, policy, installs=True):
        """Rebuild what the lists read; installs=False keeps the snapshot of the installs (policies change).
        Returns the number of (installs read, machines, softwares)."""
        return self._prepare(session, policy, installs)

    @contextmanager
    def _preparing(self):
        """One preparation at a time: the readers asking for the same one wait for it."""
        with self.db.connect() as conn:
            conn.execute(text("SELECT GET_LOCK('security.prepare_views', 600)"))
            try:
                yield
            finally:
                conn.execute(text("SELECT RELEASE_LOCK('security.prepare_views')"))

    @staticmethod
    def _replace(session, table, rows):
        """Replace the content of a prepared table by rows (dicts, read as they come); returns their number."""
        session.execute(text(f"DELETE FROM {table}"))
        rows, count = iter(rows), 0
        while chunk := list(islice(rows, 10000)):
            columns = list(chunk[0])
            session.execute(text(f"INSERT IGNORE INTO {table} ({', '.join(columns)}) "
                                 f"VALUES ({', '.join(':' + c for c in columns)})"), chunk)
            count += len(chunk)
        return count

    def _prepare(self, session, policy, installs):
        """Under policy, the display policies in base, in one transaction (readers keep the previous state
        until the commit):
        - software_machines: who has which vulnerable software version, from the GLPI inventory (if installs);
        - machine_stats, software_stats: CVE counters of every machine and displayed software;
        - entity_cves: which entity is touched by which CVE, on how many machines.

        Always the whole park: the links stored by a scan of one machine concern every machine having the
        same versions.
        """
        mark = _policies_mark(policy)
        with self._preparing():
            session.rollback()  # sees what the preparation waited for has committed
            stored = self._mark(session)
            if not installs and stored == mark:
                return None
            # Compared as Python does: neither case nor trailing spaces folded
            software = {(r[0], r[1]): (r[2], r[3]) for r in session.execute(text(f"""
                SELECT glpi_software_name COLLATE {EXACT} AS name, software_version COLLATE {EXACT} AS version,
                       MIN(source_package), MIN(software_name)
                FROM software_cves GROUP BY name, version"""))}
            count = None
            if installs or stored is None:
                count = self._replace(session, 'software_machines', self._install_rows(software))

            # Links of every CVE: the lists of CVEs filter them as they read (_cves_where), the counters here
            by_key, info = self._links(session, policy, self._cves(session)), self._cves(session, policy)
            exploited = {pk for pk, cve in info.items() if cve[2]}

            def counters(cve_pks):
                cve_pks = cve_pks & info.keys()
                hit = _stats(cve_pks & exploited, info)
                return {**_stats(cve_pks, info), **{column: hit[name] for name, column in EXPLOITED_COUNTERS.items()}}

            where, params = _computers_where()
            entity_of = dict(_glpi(f"SELECT c.id, c.entities_id FROM glpi_computers c WHERE {where}", **params))
            keys = self._keys_by_machine(self._snapshot(session, list(entity_of)))
            software_of = {machine_id: frozenset(keys.get(machine_id, ())) for machine_id in entity_of}
            # Machines having the same vulnerable software share their CVEs and counters
            cves_of = {software: self._cves_of(software, by_key) for software in set(software_of.values())}
            shared = {software: counters(cve_pks) for software, cve_pks in cves_of.items()}
            machines = self._replace(session, 'machine_stats', (
                {'machine_id': machine_id, **shared[software]} for machine_id, software in software_of.items()))

            groups = {}  # (displayed name, version, platform or '' for all) -> [CVEs, GLPI names]
            for name, version, platform, shown in session.execute(text("""
                    SELECT DISTINCT glpi_software_name, software_version, platform, software_name
                    FROM software_machines""")):
                for scope in {'', platform}:
                    cve_pks, names = groups.setdefault((shown, version, scope), (set(), set()))
                    cve_pks |= by_key.get((name, version, platform), set())
                    names.add(name)
            extensions, systems = self._categories({name for _, names in groups.values() for name in names})
            rows = ({'software_name': shown, 'software_version': version, 'platform': scope,
                     'linux': any(software.get((name, version), (None,))[0] for name in names),
                     'is_extension': bool(names & extensions), 'is_os': bool(names & systems), **counters(cve_pks)}
                    for (shown, version, scope), (cve_pks, names) in groups.items())
            rows = [row for row in rows if row['total_cves']]
            self._replace(session, 'software_stats', rows)
            softwares = sum(1 for row in rows if not row['platform'])  # the displayed ones

            touched = {}  # (platform, entity) -> Counter of its machines by CVE; platform '' = every machine
            for platform in MACHINE_PLATFORMS:
                for machine_id in self._computer_ids(**_scope(policy, platform=platform)):
                    if machine_id in software_of:
                        touched.setdefault((platform, entity_of[machine_id]), Counter()).update(
                            cves_of[software_of[machine_id]])
            self._replace(session, 'entity_cves', (
                {'platform': platform, 'entity_id': entity_id, 'cve_id': pk, 'machines': number}
                for (platform, entity_id), cves in touched.items() for pk, number in cves.items()))

            session.execute(text("""
                INSERT INTO policies (category, `key`, value) VALUES ('prepared', 'policies', :mark)
                ON DUPLICATE KEY UPDATE value = :mark, updated_at = NOW()"""), {'mark': mark})
            session.commit()
            return count, machines, softwares

    @staticmethod
    def _keys_by_machine(installs):
        keys = {}
        for key, machine_ids in installs.items():
            for machine_id in machine_ids:
                keys.setdefault(machine_id, set()).add(key)
        return keys

    @staticmethod
    def _cves_of(keys, by_key):
        return set().union(*(by_key.get(key, ()) for key in keys))

    @staticmethod
    def _categories(names):
        """(browser extensions, Windows systems) among the GLPI names."""
        return (_glpi_names("SELECT name FROM glpi_softwares WHERE comment LIKE :ext AND name IN :names",
                            names, ext='%Extension Navigateur%'),
                _glpi_names("SELECT name FROM glpi_operatingsystems WHERE name LIKE :win AND name IN :names",
                            names, win='%windows%'))

    def _install_rows(self, software):
        """Rows of software_machines read from the GLPI inventory, for software {(GLPI name, version): (source
        package, name given by CVE Central)}.

        Kernels: the inventory does not tell which one runs; only the newest of a source package is kept on
        a machine.
        """
        platform_of = {}
        for platform in PLATFORMS:
            for machine_id in self._computer_ids(platform=platform):
                platform_of.setdefault(machine_id, platform)
        kernels = {}  # (machine, source package) -> rows
        for name, version, machine_id in self._inventory(sorted({name for name, _ in software})):
            source, shown = software.get((name, version or ''), (None, None))
            if shown is None:
                continue
            row = {'glpi_software_name': name, 'software_version': version or '', 'machine_id': machine_id,
                   'platform': platform_of.get(machine_id, ''), 'software_name': source or shown}
            if _is_kernel(source, name):
                kernels.setdefault((machine_id, source), []).append(row)
            else:
                yield row
        for rows in kernels.values():
            newest = max(_dpkg_key(row['software_version']) for row in rows)
            yield from (row for row in rows if _dpkg_key(row['software_version']) == newest)

    def _cve_details(self, session, pks):
        if not pks:
            return {}
        rows = _run(session, """
            SELECT id, cve_id, severity, cvss_score, description, published_at, last_modified, exploited_since, euvd_id
            FROM cves WHERE id IN :pks""", pks=pks)
        return {r.id: r for r in rows}

    def _page_links(self, session, policy, page, where='', **params):
        """Links of the CVEs of a page kept by the display policies, plus where."""
        if not page:
            return []
        return self._link_rows(session, policy, f"{where} AND sc.cve_id IN :page", page=page, **params)

    def _cve_list(self, session, policy, cve_pks, info, start, limit, keys=None, where='', **params):
        """One entry per CVE of cve_pks, highest CVSS first, with its links matching where (and installed as
        keys (GLPI name, version, platform))."""
        ordered = sorted(cve_pks, key=lambda pk: (info[pk][2], info[pk][1], pk), reverse=True)
        page = ordered[start:start + limit]
        details = self._cve_details(session, page)
        cves = {pk: {'names': set(), 'versions': set(), 'fixes': set()} for pk in page}
        for r in self._page_links(session, policy, page, where, **params):
            if keys is None or _installed(r, keys):
                cves[r.cve_id]['names'].add(r.software_name)
                cves[r.cve_id]['versions'].add(r.software_version)
                cves[r.cve_id]['fixes'].add(r.fix_available)
        data = [{
            'id': pk,
            'cve_id': details[pk].cve_id,
            'cvss_score': _cvss(info[pk][1]),
            'severity': info[pk][0],
            'description': details[pk].description,
            'published_at': _date(details[pk].published_at),
            'last_modified': _date(details[pk].last_modified),
            'exploited_since': _date(details[pk].exploited_since),
            'euvd_id': details[pk].euvd_id,
            'fix_available': _fix(cves[pk]['fixes']),
            'software_name': ', '.join(sorted(cves[pk]['names'])),
            'software_version': ', '.join(sorted(cves[pk]['versions']))
        } for pk in page]
        return {'total': len(ordered), 'data': data}

    @staticmethod
    def machine_name(id_glpi, entity_ids=None):
        """Hostname of an active computer within entity_ids, None otherwise."""
        if entity_ids is not None and not entity_ids:
            return None
        where, params = _computers_where(entity_ids=entity_ids, machine_ids=[id_glpi])
        rows = _glpi(f"SELECT c.name FROM glpi_computers c WHERE {where}", **params)
        return (rows[0][0] or f"ID:{id_glpi}") if rows else None

    # =========================================================================
    # Dashboard / Summary
    # =========================================================================
    @DatabaseHelper._sessionm
    def get_dashboard_summary(self, session, entity_ids=None, policy=None, platform='', exploited_only=False):
        """Dashboard counters filtered by entity and display policies."""
        stats, machines = _stats(set(), {}), 0
        try:
            source, params = self._entity_cves(session, policy, entity_ids, platform, exploited_only=exploited_only)
            stats = _counters(_run(session, f"""
                SELECT {CVE_STATS}
                FROM (SELECT DISTINCT c.id, c.severity, c.exploited_since, c.cvss_score {source}) c""", **params).one())
            in_scope = self._computer_ids(**_scope(policy, entity_ids, platform))
            if in_scope:
                machines = _run(session, f"""
                    SELECT COUNT(*) FROM machine_stats WHERE machine_id IN :machine_ids
                    AND {'exploited' if exploited_only else 'total_cves'} > 0""", machine_ids=in_scope).scalar()
        except Exception as e:
            logger.error(f"Error in get_dashboard_summary: {e}")

        last = session.query(Scan).order_by(desc(Scan.started_at)).first()
        stats.pop('max_cvss')
        return {**stats, 'machines_affected': machines, 'last_scan': last and {
            'id': last.id,
            'started_at': _date(last.started_at),
            'finished_at': _date(last.finished_at),
            'status': last.status,
            'softwares_sent': last.softwares_sent,
            'cves_received': last.cves_received}}

    def _entity_cves(self, session, policy, entity_ids, platform, severity=None, exploited_only=False, filter_str=''):
        """(FROM and WHERE clauses, params) of the CVEs `c` kept by the display policies touching entity_ids
        (None = all) on platform, as prepared in entity_cves `ec`: one row per entity and CVE."""
        self._prepared(session, policy)
        where, params = _cves_where(policy, severity, exploited_only, filter_str)
        params['platform'] = platform if platform in PLATFORMS else ''
        if entity_ids is not None:
            where += " AND ec.entity_id IN :entity_ids"
            params['entity_ids'] = entity_ids
        return f"FROM entity_cves ec JOIN cves c ON c.id = ec.cve_id WHERE ec.platform = :platform AND {where}", params

    # =========================================================================
    # CVE List (toutes les CVEs connues pour les logiciels du parc)
    # =========================================================================
    @DatabaseHelper._sessionm
    def get_cves(self, session, start=0, limit=50, filter_str='', severity=None, entity_ids=None,
                 policy=None, platform='', exploited_only=False):
        """Paginated CVEs present in the park, with their affected machine count."""
        try:
            source, params = self._entity_cves(session, policy, entity_ids, platform, severity, exploited_only,
                                               filter_str)
            total = _run(session, f"SELECT COUNT(DISTINCT c.id) {source}", **params).scalar()
            machines = {r.id: int(r.machines) for r in _run(session, f"""
                SELECT c.id, SUM(ec.machines) AS machines {source}
                GROUP BY c.id
                ORDER BY MAX(c.exploited_since IS NOT NULL) DESC, COALESCE(MAX(c.cvss_score), 0) DESC, c.id DESC
                LIMIT :limit OFFSET :start""", start=start, limit=limit, **params)}
            page = list(machines)
            details = self._cve_details(session, page)
            links = self._page_links(session, policy, page)
            installs = self._installs(session, policy, sorted({r.glpi_software_name for r in links}),
                                      **_scope(policy, entity_ids, platform))
            softwares = {}
            for r in links:
                if _installed(r, installs):
                    softwares.setdefault(r.cve_id, set()).add((r.software_name, r.software_version))
            data = [{
                'id': pk,
                'cve_id': details[pk].cve_id,
                'cvss_score': _cvss(details[pk].cvss_score),
                'severity': details[pk].severity,
                'description': details[pk].description,
                'published_at': _date(details[pk].published_at),
                'exploited_since': _date(details[pk].exploited_since),
                'euvd_id': details[pk].euvd_id,
                'softwares': [{'name': n, 'version': v} for n, v in sorted(softwares.get(pk, ()))],
                'machines_affected': machines[pk]
            } for pk in page]
            return {'total': total, 'data': data}
        except Exception as e:
            logger.error(f"Error getting CVEs: {e}")
            return {'total': 0, 'data': []}

    @DatabaseHelper._sessionm
    def get_cve_details(self, session, cve_id_str, entity_ids=None, policy=None):
        """A CVE with its software links and the affected machines within entity_ids."""
        cve = session.query(Cve).filter(Cve.cve_id == cve_id_str).first()
        if not cve:
            return None

        links = session.query(SoftwareCve).filter(SoftwareCve.cve_id == cve.id).all()
        if not (policy or {}).get('show_unfixed'):
            links = [sc for sc in links if sc.fix_available is not False]
        softwares = [{'name': sc.software_name, 'version': sc.software_version,
                      'fix_available': sc.fix_available} for sc in links]

        machines = []
        by_key = {(sc.glpi_software_name, sc.software_version): sc for sc in links if sc.glpi_software_name}
        try:
            installs = self._installs(session, policy, self._names(by_key), **_scope(policy, entity_ids))
            found = [(machine_id, by_key[key[:2]]) for key, ids in installs.items()
                     if key[:2] in by_key and _targets(by_key[key[:2]].target_platform, key[2]) for machine_id in ids]
            if found:
                hosts = dict(_glpi("SELECT c.id, c.name FROM glpi_computers c WHERE c.id IN :ids",
                                   ids={machine_id for machine_id, _ in found}))
                machines = sorted(({'id_glpi': machine_id, 'hostname': hosts.get(machine_id),
                                    'software_name': sc.software_name or sc.glpi_software_name,
                                    'software_version': sc.software_version}
                                   for machine_id, sc in found),
                                  key=lambda m: (m['hostname'] or '', m['software_name'], m['software_version']))
        except Exception as e:
            logger.error(f"Error getting machines for CVE {cve_id_str}: {e}")

        import json
        source_urls = {}
        if cve.source_urls:
            try:
                source_urls = json.loads(cve.source_urls)
            except (json.JSONDecodeError, TypeError):
                pass

        return {
            'id': cve.id,
            'cve_id': cve.cve_id,
            'cvss_score': _cvss(cve.cvss_score),
            'severity': cve.severity,
            'description': cve.description,
            'published_at': _date(cve.published_at),
            'last_modified': _date(cve.last_modified),
            'exploited_since': _date(cve.exploited_since),
            'euvd_id': cve.euvd_id,
            'fetched_at': _date(cve.fetched_at),
            'sources': cve.sources.split(',') if cve.sources else [],
            'source_urls': source_urls,
            'softwares': softwares,
            'machines': machines
        }

    # =========================================================================
    # Machine-centric view
    # =========================================================================
    def _machine_stats(self, session, policy, machine_ids, exploited_only=False, page=None):
        """{machine id: CVE counters} of machine_ids, read from machine_stats.

        page (start, limit): only that page of the machines sorted by the database, highest risk first then
        id; with exploited_only, among the machines having an exploited CVE.
        """
        self._prepared(session, policy)
        select, order = _stored_counters(exploited_only, 'ms')
        sql = f"SELECT ms.machine_id, {select} FROM machine_stats ms WHERE ms.machine_id IN :machine_ids"
        params = {'machine_ids': machine_ids}
        if page:
            sql += (f"{' AND ms.exploited > 0' if exploited_only else ''} "
                    f"ORDER BY {order}, ms.machine_id LIMIT :limit OFFSET :start")
            params['start'], params['limit'] = page
        return {r.machine_id: _counters(r) for r in _run(session, sql, **params)}

    @staticmethod
    def _machine_row(machine_id, hostname, stats):
        """List row of a machine; without counters, the machine was not seen by the last scan."""
        counters = dict(stats.get(machine_id) or _stats(set(), {}))
        counters['risk_score'] = counters.pop('max_cvss')
        return {'id_glpi': machine_id, 'hostname': hostname, **counters}

    @DatabaseHelper._sessionm
    def get_machines_summary(self, session, start=0, limit=50, filter_str='', entity_ids=None,
                             policy=None, platform='', exploited_only=False, group_id=None, login=None,
                             ctx=None):
        """GLPI machines (of group_id if set) with their CVE counters, filtered by entity and display policies.
        exploited_only keeps only the machines having an exploited CVE."""
        try:
            machine_ids = None if group_id is None else self._group_members(session, group_id, login, ctx)
            in_scope = self._computer_ids(**_scope(policy, entity_ids, platform, hostname=filter_str,
                                                   machine_ids=machine_ids))
            if not in_scope:
                return {'total': 0, 'data': []}
            stats = self._machine_stats(session, policy, in_scope, exploited_only, (start, limit))
            page, total = list(stats), len(in_scope)
            if exploited_only:
                total = _run(session, "SELECT COUNT(*) FROM machine_stats WHERE machine_id IN :machine_ids "
                                      "AND exploited > 0", machine_ids=in_scope).scalar()
            elif len(page) < limit:
                # End of the list: the machines arrived since the last scan follow the stored ones, at zero
                stored = {r[0] for r in _run(session, "SELECT machine_id FROM machine_stats "
                                                      "WHERE machine_id IN :machine_ids", machine_ids=in_scope)}
                unknown = sorted(set(in_scope) - stored)
                page += unknown[max(0, start - len(stored)):][:limit - len(page)]
            names = dict(_glpi("SELECT c.id, c.name FROM glpi_computers c WHERE c.id IN :ids", ids=page)) if page else {}
            return {'total': total, 'data': [self._machine_row(machine_id, names.get(machine_id), stats)
                                             for machine_id in page]}
        except Exception as e:
            logger.error(f"Error getting machines summary: {e}")
            return {'total': 0, 'data': []}

    @DatabaseHelper._sessionm
    def get_machine_cves(self, session, id_glpi, start=0, limit=50, filter_str='', severity=None,
                         entity_ids=None, policy=None):
        """CVEs of the software (name and version) installed on a machine."""
        try:
            keys = set(self._installs(session, policy, machine_ids=[id_glpi], entity_ids=entity_ids))
            info = self._cves(session, policy, severity, filter_str=filter_str)
            by_key = self._links(session, policy, info, keys)
            return self._cve_list(session, policy, self._cves_of(keys, by_key), info, start, limit, keys)
        except Exception as e:
            logger.error(f"Error getting CVEs for machine {id_glpi}: {e}")
            return {'total': 0, 'data': []}

    @DatabaseHelper._sessionm
    def get_machine_softwares_summary(self, session, id_glpi, start=0, limit=50, filter_str='',
                                      category_filter='', entity_ids=None, policy=None):
        """Vulnerable software of a machine, Linux binaries grouped by source package."""
        try:
            machine_ids = self._computer_ids(entity_ids=entity_ids, machine_ids=[id_glpi])
            self._prepared(session, policy)
            platform = _run(session, "SELECT platform FROM software_machines WHERE machine_id = :id LIMIT 1",
                            id=id_glpi).scalar()
            return self._softwares_page(session, policy, machine_ids, platform, start, limit, filter_str,
                                        category_filter)
        except Exception as e:
            logger.error(f"Error getting software summary for machine {id_glpi}: {e}")
            return {'total': 0, 'data': []}

    # =========================================================================
    # Software-centric view
    # =========================================================================
    def _softwares_page(self, session, policy, machine_ids, platform, start, limit, filter_str='',
                        category_filter='', exploited_only=False):
        """{'total', 'data'} of the vulnerable software installed on machine_ids, read from software_stats,
        sorted and paginated by the database, highest risk first. platform: the one of the machines when they
        have the same, their CVEs are then the ones of that platform."""
        if not machine_ids:
            return {'total': 0, 'data': []}
        self._prepared(session, policy)
        select, order = _stored_counters(exploited_only, 'ss')
        where = "ss.platform = :platform"
        params = {'machine_ids': machine_ids, 'platform': platform if platform in PLATFORMS else ''}
        if exploited_only:
            where += " AND ss.exploited > 0"
        if category_filter in ('extension', 'software'):
            where += f" AND ss.is_extension = {int(category_filter == 'extension')}"
        if filter_str:
            where += " AND (ss.software_name LIKE :search OR ss.software_version LIKE :search)"
            params['search'] = f"%{filter_str}%"
        source = f"""
            FROM software_stats ss
            JOIN (SELECT software_name, software_version, COUNT(DISTINCT machine_id) AS machines_affected
                  FROM software_machines WHERE machine_id IN :machine_ids
                  GROUP BY software_name, software_version) sm
              ON sm.software_name = ss.software_name AND sm.software_version = ss.software_version
            WHERE {where}"""
        total = _run(session, f"SELECT COUNT(*) {source}", **params).scalar()
        rows = _run(session, f"""
            SELECT ss.software_name, ss.software_version, ss.linux, ss.is_extension, ss.is_os,
                   sm.machines_affected, {select}
            {source}
            ORDER BY {order}, ss.software_name, ss.software_version
            LIMIT :limit OFFSET :start""", start=start, limit=limit, **params)
        data = [{
            'software_name': r.software_name,
            'software_version': r.software_version,
            **_counters(r),
            'machines_affected': r.machines_affected,
            'linux': bool(r.linux),
            'is_extension': bool(r.is_extension),
            'is_os': bool(r.is_os),
            'store_version': None,
            'store_has_update': False,
            'store_package_uuid': None
        } for r in rows]
        self._enrich_with_store_info(session, data)
        return {'total': total, 'data': data}

    @DatabaseHelper._sessionm
    def get_softwares_summary(self, session, start=0, limit=50, filter_str='', entity_ids=None,
                              category_filter='', policy=None, platform='', exploited_only=False):
        """Vulnerable software of the park, Linux binaries grouped by source package."""
        try:
            machine_ids = self._computer_ids(**_scope(policy, entity_ids, platform))
            return self._softwares_page(session, policy, machine_ids, platform, start, limit, filter_str,
                                        category_filter, exploited_only)
        except Exception as e:
            logger.error(f"Error getting softwares summary: {e}")
            return {'total': 0, 'data': []}

    @DatabaseHelper._sessionm
    def get_software_cves(self, session, software_name, software_version, start=0, limit=50,
                          filter_str='', severity=None, policy=None):
        """CVEs of a displayed software version (source package, else the name given by CVE Central), on the
        platforms it is installed on."""
        try:
            where = ("AND COALESCE(sc.source_package, sc.software_name) = :sw_name "
                     "AND sc.software_version = :sw_version")
            params = {'sw_name': software_name, 'sw_version': software_version}
            self._prepared(session, policy)
            keys = {tuple(r) for r in _run(session, """
                SELECT DISTINCT glpi_software_name, software_version, platform FROM software_machines
                WHERE software_name = :sw_name AND software_version = :sw_version""", **params)} or None
            info = self._cves(session, policy, severity, filter_str=filter_str)
            cve_pks = {r.cve_id for r in self._link_rows(session, policy, where, **params)
                       if keys is None or _installed(r, keys)} & info.keys()
            return self._cve_list(session, policy, cve_pks, info, start, limit, keys, where, **params)
        except Exception as e:
            logger.error(f"Error getting CVEs for software {software_name} {software_version}: {e}")
            return {'total': 0, 'data': []}

    # =========================================================================
    # Entity / group views
    # =========================================================================
    @DatabaseHelper._sessionm
    def get_entities_summary(self, session, start=0, limit=50, filter_str='', entity_ids=None,
                             policy=None, platform='', exploited_only=False):
        """Entities (restricted to entity_ids) with their CVE counters."""
        try:
            if entity_ids is not None and not entity_ids:
                return {'total': 0, 'data': []}
            where, params = "1=1", {'start': start, 'limit': limit}
            if filter_str:
                where += " AND e.name LIKE :search"
                params['search'] = f"%{filter_str}%"
            if entity_ids is not None:
                where += " AND e.id IN :entity_ids"
                params['entity_ids'] = entity_ids

            total = _glpi(f"SELECT COUNT(*) FROM glpi_entities e WHERE {where}", **params)[0][0]
            rows = _glpi(f"""
                SELECT e.id, e.name, e.completename FROM glpi_entities e
                WHERE {where} ORDER BY e.name LIMIT :limit OFFSET :start""", **params)
            if not rows:
                return {'total': total, 'data': []}

            computers = _scope(policy, [r.id for r in rows], platform)
            cwhere, cparams = _computers_where(**computers)
            entity_of = dict(_glpi(f"SELECT c.id, c.entities_id FROM glpi_computers c WHERE {cwhere}", **cparams))

            source, params = self._entity_cves(session, policy, [r.id for r in rows], platform,
                                               exploited_only=exploited_only)
            stats = {r.entity_id: _counters(r) for r in _run(
                session, f"SELECT ec.entity_id, {CVE_STATS} {source} GROUP BY ec.entity_id", **params)}

            machines_count = Counter(entity_of.values())
            data = [{
                'entity_id': r.id,
                'entity_name': r.name,
                'entity_fullname': r.completename or r.name,
                'machines_count': machines_count[r.id],
                **(stats.get(r.id) or _stats(set(), {}))
            } for r in rows]
            data.sort(key=lambda x: (float(x['max_cvss']), x['total_cves']), reverse=True)
            return {'total': total, 'data': data}
        except Exception as e:
            logger.error(f"Error getting entities summary: {e}")
            return {'total': 0, 'data': []}

    @DatabaseHelper._sessionm
    def get_groups_summary(self, session, start=0, limit=50, filter_str='', login=None, entity_ids=None,
                           policy=None, platform='', exploited_only=False, ctx=None):
        """Groups visible to login (None = all) with their CVE counters on the machines in scope."""
        try:
            where, params = _groups_where(login)
            params.update(start=start, limit=limit)
            if filter_str:
                where += " AND g.name LIKE :search"
                params['search'] = f"%{filter_str}%"
            excluded_groups = (policy or {}).get('excluded_groups_ids')
            if excluded_groups:
                where += " AND g.id NOT IN :excluded_groups"
                params['excluded_groups'] = [int(g) for g in excluded_groups]

            total = _run(session, f"SELECT COUNT(*) FROM dyngroup.Groups g WHERE {where}", **params).scalar() or 0
            rows = _run(session, f"""
                SELECT g.id, g.name, {GROUP_IS_DYNAMIC} AS is_dynamic
                FROM dyngroup.Groups g
                WHERE {where} ORDER BY g.name LIMIT :limit OFFSET :start""", **params).fetchall()
            if not rows:
                return {'total': total, 'data': []}

            group_machines = self._groups_members(session, {r.id: r.is_dynamic for r in rows}, ctx)
            visible = set(self._computer_ids(**_scope(policy, entity_ids, platform,
                                                      machine_ids=set().union(*group_machines.values()))))

            by_key, info = self._index(session, policy, exploited_only=exploited_only)
            keys = self._keys_by_machine(self._installs(session, policy, self._names(by_key), machine_ids=visible))

            data = []
            for r in rows:
                machines = group_machines[r.id] & visible
                data.append({
                    'group_id': r.id,
                    'group_name': r.name,
                    'group_type': 'Dynamic' if r.is_dynamic else 'Static',
                    'machines_count': len(machines),
                    **_stats(self._cves_of(set().union(*(keys.get(m, ()) for m in machines)), by_key), info)
                })
            data.sort(key=lambda x: (float(x['max_cvss']), x['total_cves']), reverse=True)
            return {'total': total, 'data': data}
        except Exception as e:
            logger.error(f"Error getting groups summary: {e}")
            return {'total': 0, 'data': []}

    def _groups_members(self, session, groups, ctx=None):
        """{group id: set(machine id)} of groups {id: is_dynamic}.

        Stored results first; a dynamic group without any is a request, answered by dyngroup
        for ctx (security context of the user, skipped when None).
        """
        members = {group_id: set() for group_id in groups}
        for group_id, uuid in _run(session, """
                SELECT r.FK_groups, dm.uuid FROM dyngroup.Results r
                JOIN dyngroup.Machines dm ON dm.id = r.FK_machines
                WHERE r.FK_groups IN :group_ids""", group_ids=list(members)):
            members[group_id].add(_uuid_to_id(uuid))
        if ctx is not None:
            for group_id, is_dynamic in groups.items():
                if is_dynamic and not members[group_id]:
                    try:
                        uuids = ComputerGroupManager().requestresult_group(ctx, group_id, 0, -1, '')
                        members[group_id].update(_uuid_to_id(uuid) for uuid in uuids)
                    except Exception as e:
                        logger.error(f"Error resolving dynamic group {group_id}: {e}")
        return {group_id: ids - {None} for group_id, ids in members.items()}

    def _group_members(self, session, group_id, login=None, ctx=None):
        """Machine ids of a group, empty when the group is not visible to login."""
        where, params = _groups_where(login)
        group = _run(session, f"""
            SELECT g.id, {GROUP_IS_DYNAMIC} AS is_dynamic FROM dyngroup.Groups g
            WHERE g.id = :group_id AND {where}""", group_id=group_id, **params).first()
        if group is None:
            return set()
        return self._groups_members(session, {group.id: group.is_dynamic}, ctx)[group.id]

    @DatabaseHelper._sessionm
    def get_groups_list(self, session, login=None, policy=None):
        """[{id, name}] of the groups visible to login, by name."""
        where, params = _groups_where(login)
        excluded = (policy or {}).get('excluded_groups_ids')
        if excluded:
            where += " AND g.id NOT IN :excluded_groups"
            params['excluded_groups'] = [int(g) for g in excluded]
        rows = _run(session, f"SELECT g.id, g.name FROM dyngroup.Groups g WHERE {where} ORDER BY g.name", **params)
        return [{'id': r.id, 'name': r.name} for r in rows]

    @DatabaseHelper._sessionm
    def get_group_machines(self, session, group_id, start=0, limit=50, filter_str='', login=None,
                           entity_ids=None, policy=None, ctx=None):
        """Machines in scope of a group visible to login, with their CVE counters."""
        try:
            machine_ids = self._group_members(session, group_id, login, ctx)
            if not machine_ids or (entity_ids is not None and not entity_ids):
                return {'total': 0, 'data': []}

            where, params = _computers_where(**_scope(policy, entity_ids, machine_ids=machine_ids,
                                                      hostname=filter_str))
            total = _glpi(f"SELECT COUNT(*) FROM glpi_computers c WHERE {where}", **params)[0][0]
            machines = _glpi(f"""
                SELECT c.id, c.name FROM glpi_computers c
                WHERE {where} ORDER BY c.name LIMIT :limit OFFSET :start""",
                             start=start, limit=limit, **params)
            if not machines:
                return {'total': total, 'data': []}
            stats = self._machine_stats(session, policy, [m.id for m in machines])
            data = [self._machine_row(m.id, m.name, stats) for m in machines]
            data.sort(key=lambda x: (-float(x['risk_score']), x['hostname'] or ''))
            return {'total': total, 'data': data}
        except Exception as e:
            logger.error(f"Error getting group machines: {e}")
            return {'total': 0, 'data': []}

    # =========================================================================
    # Group creation helpers
    # =========================================================================
    @DatabaseHelper._sessionm
    def get_machines_by_severity(self, session, severity, entity_ids=None, policy=None, platform='',
                                 exploited_only=False, filter_str=''):
        """Machines having a software version with a CVE of the given severity."""
        try:
            by_key, _ = self._index(session, policy, severity, exploited_only, filter_str)
            installs = self._installs(session, policy, self._names(by_key), **_scope(policy, entity_ids, platform))
            machine_ids = set().union(*(ids for key, ids in installs.items() if key in by_key))
            if not machine_ids:
                return []
            rows = _glpi("SELECT c.id, c.name FROM glpi_computers c WHERE c.id IN :ids ORDER BY c.name",
                         ids=machine_ids)
            return [{'uuid': f"UUID{machine_id}", 'hostname': hostname} for machine_id, hostname in rows]
        except Exception as e:
            logger.error(f"Error getting machines by severity {severity}: {e}")
            return []

    # =========================================================================
    # CVE Management (add/update from scanner)
    # =========================================================================
    @DatabaseHelper._sessionm
    def add_cve(self, session, cve_id, cvss_score, severity, description, published_at=None, last_modified=None,
                sources=None, source_urls=None, exploited_since=None, euvd_id=None):
        """Add or update a CVE in local cache

        Args:
            sources: List of source names (e.g., ['circl', 'nvd']) or None
            source_urls: Dict of source URLs (e.g., {'nvd': 'https://...', 'circl': 'https://...'}) or None
        """
        import json

        # Convert sources list to comma-separated string
        sources_str = ','.join(sources) if sources else None

        # Convert source_urls dict to JSON string
        source_urls_str = json.dumps(source_urls) if source_urls else None

        cve = session.query(Cve).filter(Cve.cve_id == cve_id).first()

        if cve:
            # Update existing
            cve.cvss_score = cvss_score
            cve.severity = severity
            cve.description = description
            if published_at:
                cve.published_at = published_at
            if last_modified:
                cve.last_modified = last_modified
            if exploited_since:
                cve.exploited_since = exploited_since
            if euvd_id:
                cve.euvd_id = euvd_id
            if sources_str:
                cve.sources = sources_str
            if source_urls_str:
                cve.source_urls = source_urls_str
            cve.fetched_at = datetime.utcnow()
        else:
            # Create new
            cve = Cve(
                cve_id=cve_id,
                cvss_score=cvss_score,
                severity=severity,
                description=description,
                published_at=published_at,
                last_modified=last_modified,
                exploited_since=exploited_since,
                euvd_id=euvd_id,
                sources=sources_str,
                source_urls=source_urls_str
            )
            session.add(cve)

        try:
            session.commit()
            return cve.id
        except IntegrityError:
            # Course entre deux appels (CVE partagée par plusieurs logiciels) : le
            # check-then-insert ci-dessus n'est pas atomique, une CVE peut avoir ete
            # inseree entre-temps -> collision uk_cve_id. On repart proprement et on
            # renvoie l'id existant au lieu de perdre la CVE et son lien.
            session.rollback()
            existing = session.query(Cve).filter(Cve.cve_id == cve_id).first()
            return existing.id if existing else None

    @DatabaseHelper._sessionm
    def link_software_cve(self, session, software_name, software_version, cve_db_id,
                          glpi_software_name, target_platform=None, source_package=None, fix_available=None):
        """Upsert the link (glpi_software_name, software_version) -> CVE."""
        session.execute(text("""
            INSERT INTO software_cves (software_name, software_version, glpi_software_name,
                                       source_package, target_platform, fix_available, cve_id, created_at)
            VALUES (:name, :version, :glpi_name, :source_package, :target_platform, :fix_available, :cve_pk, NOW())
            ON DUPLICATE KEY UPDATE
                software_name = VALUES(software_name),
                source_package = COALESCE(VALUES(source_package), source_package),
                target_platform = COALESCE(VALUES(target_platform), target_platform),
                fix_available = VALUES(fix_available)
        """), {
            'name': software_name,
            'version': software_version,
            'glpi_name': glpi_software_name,
            'source_package': source_package,
            'target_platform': target_platform,
            'fix_available': fix_available,
            'cve_pk': cve_db_id
        })
        session.commit()

    @DatabaseHelper._sessionm
    def prune_stale_cves(self, session, scanned, confirmed, full=False):
        """Remove the links no longer confirmed by a successful scan, then the orphan CVEs.

        scanned: set of (glpi_software_name, software_version) sent in this scan.
        confirmed: {(glpi_software_name, software_version): set(cve_id)} received in this scan.
        full: the scan covered the whole park, the links of the versions it did not send (no longer
        installed anywhere) are removed too. Otherwise the links of other versions are never touched.
        """
        if not scanned:
            return 0
        where, params = ("1=1", {}) if full else ("sc.glpi_software_name IN :names",
                                                  {'names': {name for name, _ in scanned}})
        rows = _run(session, f"""
            SELECT sc.id, sc.glpi_software_name, sc.software_version, sc.cve_id AS cve_pk, c.cve_id
            FROM software_cves sc
            JOIN cves c ON c.id = sc.cve_id
            WHERE {where}""", **params)
        stale, cve_pks = [], set()
        for r in rows:
            key = (r.glpi_software_name, r.software_version)
            if (full or key in scanned) and r.cve_id not in confirmed.get(key, ()):
                stale.append(r.id)
                cve_pks.add(r.cve_pk)
        for i in range(0, len(stale), 1000):
            _run(session, "DELETE FROM software_cves WHERE id IN :ids", ids=stale[i:i + 1000])
        if cve_pks:
            _run(session, """
                DELETE FROM cves WHERE id IN :pks
                AND NOT EXISTS (SELECT 1 FROM software_cves sc WHERE sc.cve_id = cves.id)""",
                 pks=cve_pks)
        session.commit()
        return len(stale)


    # =========================================================================
    # Scans history
    # =========================================================================
    @DatabaseHelper._sessionm
    def create_scan(self, session):
        """Create a new scan entry"""
        result = session.execute(
            text("INSERT INTO scans (started_at, status) VALUES (NOW(), 'running')")
        )
        session.commit()
        # Get the last inserted ID - use lastrowid which is more reliable after TRUNCATE
        scan_id = result.lastrowid
        if not scan_id:
            # Fallback: query the max id
            id_result = session.execute(text("SELECT MAX(id) FROM scans"))
            scan_id = id_result.scalar() or 0
        return scan_id

    @DatabaseHelper._sessionm
    def complete_scan(self, session, scan_id, softwares_sent, cves_received, error_message=None):
        """Close a scan: 'failed' when error_message is set, 'completed' otherwise."""
        session.execute(
            text("""UPDATE scans SET
                    finished_at = NOW(),
                    status = :status,
                    softwares_sent = :softwares_sent,
                    cves_received = :cves_received,
                    error_message = :error_message
                    WHERE id = :scan_id"""),
            {
                'status': 'failed' if error_message else 'completed',
                'softwares_sent': softwares_sent,
                'cves_received': cves_received,
                'error_message': error_message,
                'scan_id': scan_id
            }
        )
        session.commit()
        return True


    # =========================================================================
    # Policies Management (stored in DB for UI editing)
    # =========================================================================
    @DatabaseHelper._sessionm
    def get_all_policies(self, session):
        """Get all policies from database, grouped by category.

        Returns:
            dict: {'display': {...}, 'policy': {...}, 'exclusions': {...}}
        """
        import json
        try:
            result = session.execute(text("""
                SELECT category, `key`, value FROM policies
            """))

            policies = {}
            for row in result:
                category, key, value = row
                if category not in policies:
                    policies[category] = {}

                # Try to parse JSON for list values
                try:
                    parsed = json.loads(value) if value else value
                    policies[category][key] = parsed
                except (json.JSONDecodeError, TypeError):
                    policies[category][key] = value

            return policies
        except Exception as e:
            logger.debug(f"Could not get policies from DB: {e}")
            return {}

    @DatabaseHelper._sessionm
    def set_policies_bulk(self, session, policies, user=None):
        """Set multiple policies at once.

        Args:
            policies: dict like {'display': {'min_severity': 'Medium'}, 'exclusions': {'cve_ids': [...]}}
            user: username making the change

        Returns:
            bool: True on success
        """
        import json

        try:
            for category, settings in policies.items():
                if category not in ('display', 'policy', 'exclusions'):
                    continue
                for key, value in settings.items():
                    # JSON encode lists and dicts
                    if isinstance(value, (list, dict)):
                        value_str = json.dumps(value)
                    elif isinstance(value, bool):
                        value_str = 'true' if value else 'false'
                    else:
                        value_str = str(value) if value is not None else ''

                    session.execute(text("""
                        INSERT INTO policies (category, `key`, value, updated_by, updated_at)
                        VALUES (:category, :key, :value, :user, NOW())
                        ON DUPLICATE KEY UPDATE
                            value = :value,
                            updated_by = :user,
                            updated_at = NOW()
                    """), {
                        'category': category,
                        'key': key,
                        'value': value_str,
                        'user': user
                    })

            session.commit()
            return True
        except Exception as e:
            logger.error(f"Error setting policies bulk: {e}")
            return False

    @DatabaseHelper._sessionm
    def reset_display_policies(self, session, user=None):
        """Reset only display policies to default values, keeping exclusions intact.

        Reads defaults from policies_defaults table.

        Args:
            user: username making the change (default: 'system')

        Returns:
            bool: True on success
        """
        if user is None:
            user = 'system'

        try:
            # Delete only display policies
            session.execute(text("DELETE FROM policies WHERE category = 'display'"))

            # Reinsert from policies_defaults table
            session.execute(text("""
                INSERT INTO policies (category, `key`, value, updated_by, updated_at)
                SELECT category, `key`, value, :user, NOW()
                FROM policies_defaults
                WHERE category = 'display'
            """), {'user': user})

            session.commit()
            logger.info(f"Display policies reset to defaults by user '{user}'")
            return True
        except Exception as e:
            logger.error(f"Error resetting display policies: {e}")
            return False

    # =========================================================================
    # Store integration methods
    # =========================================================================

    def _enrich_with_store_info(self, session, results):
        """Store update of each Windows row: the Windows build of the same track, surely newer.

        The Store has one build per OS / arch / track (win/linux/mac, x64, stable/esr/lts). Linux rows are
        distro packages, fixed by the distribution (apt), never by the Store.
        """
        if all(software.get('linux') for software in results):
            return
        try:
            from mmc.plugins.store import get_all_software, get_client_subscriptions
            from mmc.plugins.store.config import StoreConfig
            config = StoreConfig("store")
            subscribed = set(get_client_subscriptions() or [])
            builds = {}
            for soft in get_all_software().get('data', []):
                if soft.get('name') and soft.get('version'):
                    builds.setdefault((soft['name'].lower(), soft.get('os')), []).append(soft)

            for software in results:
                if software.get('linux'):
                    continue
                glpi_name = software['software_name'].lower()
                # Longest Store name contained in the GLPI name ("Mozilla Firefox (x64 fr)" -> "firefox")
                names = [n for n, o in builds if o == 'win' and n in glpi_name]
                if not names:
                    continue
                build = self._store_build(builds[max(names, key=len), 'win'], glpi_name, subscribed)
                software['store_name'] = build['name']
                software['store_version'] = build['version']
                # Déployable seulement si abonné, présent sur le serveur et sûrement plus récent : des numérotations
                # différentes (Teams : installeur 1.0 / application 25290) ressembleraient à un retour en arrière
                if (build['id'] in subscribed
                        and self._is_version_newer(build['version'], software['software_version']) is True):
                    software['store_package_uuid'] = self._local_package(build, config)
                    software['store_has_update'] = software['store_package_uuid'] is not None
        except Exception as e:
            logger.warning(f"Could not enrich with store info: {e}")

    @staticmethod
    def _local_package(build, config):
        """Package of the build present on the server (one per language), in the order of the Store `lang`."""
        uuids = (build.get('package_uuids') or '').split(',')
        langs = (build.get('downloaded_langs') or '').split(',')
        present = [u for u in uuids if u and os.path.isfile(os.path.join(config.packages_path, u, 'conf.json'))]
        if len(uuids) == len(langs):
            by_lang = dict(zip(langs, uuids))
            wanted = [by_lang.get(lang.strip()) for lang in config.lang.split(',')]
            present = [u for u in wanted if u in present] or present
        return present[0] if present else None

    @staticmethod
    def _store_build(candidates, glpi_name, subscribed):
        """Build of the same track (esr, lts… in the name, else stable), subscribed and x64 first."""
        track = next((t for t in ('esr', 'lts', 'beta') if t in glpi_name), 'stable')
        return max(candidates, key=lambda b: (b.get('track') == track, b['id'] in subscribed, b.get('arch') == 'x64'))

    @staticmethod
    def _is_version_newer(store_version, installed_version):
        """True if the Store version is newer, False if not, None when the numbering differs
        (Teams: installer 1.0.2508703 / application 25290.205): no way to tell."""
        def numbers(version):
            upstream = re.sub(r'^\d+:', '', version or '').split('-')[0]  # 2:4.17.12-1 -> 4.17.12
            return [int(n) for n in re.findall(r'\d+', upstream)]
        store, installed = numbers(store_version), numbers(installed_version)
        if not store or not installed:
            return False
        if max(store[0], installed[0]) > 10 * max(min(store[0], installed[0]), 1):
            return None
        return store > installed

    @DatabaseHelper._sessionm
    def get_machines_for_vulnerable_software(self, session, software_name, software_version,
                                              entity_ids=None, start=0, limit=100, filter_str='', policy=None):
        """Machines in entity_ids (None = all) having a vulnerable software version, by hostname.

        software_name is the displayed one: on Linux a source package (freerdp2) groups several binaries
        (libfreerdp2-2, libwinpr2-2…), glpi_software_name is the first one the machine has.
        """
        try:
            machine_ids = self._computer_ids(entity_ids=entity_ids, hostname=filter_str)
            if not machine_ids:
                return {'total': 0, 'data': []}
            self._prepared(session, policy)
            names = dict(_run(session, """
                SELECT machine_id, MIN(glpi_software_name) FROM software_machines
                WHERE software_name = :name AND software_version = :version AND machine_id IN :machine_ids
                GROUP BY machine_id""", name=software_name, version=software_version, machine_ids=machine_ids).all())
            if not names:
                return {'total': 0, 'data': []}
            rows = _glpi("""
                SELECT c.id, c.name, c.entities_id, e.name
                FROM glpi_computers c
                LEFT JOIN glpi_entities e ON e.id = c.entities_id
                WHERE c.id IN :ids
                ORDER BY c.name
                LIMIT :limit OFFSET :start""", ids=set(names), limit=int(limit), start=int(start))
            data = [{'id': machine_id, 'uuid': f"UUID{machine_id}", 'hostname': hostname,
                     'entity_id': entity_id, 'entity_name': entity_name or 'Root',
                     'glpi_software_name': names[machine_id], 'installed_version': software_version}
                    for machine_id, hostname, entity_id, entity_name in rows]
            return {'total': len(names), 'data': data}
        except Exception as e:
            logger.error(f"Error getting machines for vulnerable software '{software_name}': {e}")
            return {'total': 0, 'data': []}
