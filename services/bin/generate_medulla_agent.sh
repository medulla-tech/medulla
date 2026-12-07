#!/bin/bash
#
# (c) 2022 Siveo, http://siveo.net
# (c) 2024-2026 Medulla, http://www.medulla-tech.io
#
# This file is part of Medulla
#
# Medulla is free software; you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation; either version 2 of the License, or
# (at your option) any later version.
#
# Medulla is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with Medulla; if not, write to the Free Software
# Foundation, Inc., 51 Franklin Street, Fifth Floor, Boston,
# MA 02110-1301, USA.
#
# Generation of the Medulla agents:
#   - the untagged agent (root entity), always generated, served from
#     /var/lib/pulse2/clients/{win,lin,mac}/
#   - one tagged agent per active entity, served from
#     /var/lib/pulse2/medulla_agent/<dl_tag>/
#
#   - one tagged agent per entity of the attached ITSM (GLPI / ITSM-NG,
#     internal or external, read-write or read-only) that is not managed by
#     Medulla, served from /var/lib/pulse2/medulla_agent/itsm-<tag>/
#
# Nothing is ever written in admin.saas_organisations nor in the ITSM: the
# ITSM entities are only read (glpi_entities). The web interface resolves the
# itsm-<tag> directory through admin.get_dl_tag().

# PARAMETERS TO BE SET

DEST=/var/lib/pulse2/medulla_agent
CLIENTS=/var/lib/pulse2/clients
AGENTVERSION_FILE=/var/lib/pulse2/xmpp_baseremoteagent/agentversion
LOGFILE=/var/log/mmc/medulla-agent-generation-lastexecutiondetails.log
LOCKFILE=/var/lock/generate_medulla_agent.lock
ADMIN_INI=/etc/mmc/plugins/admin.ini
XMPP_INI=/etc/mmc/plugins/xmppmaster.ini
ITSM_INI=/etc/mmc/plugins/glpi.ini
ADMIN_DBNAME='admin'
# Tag format accepted for a tagged agent (the tag is used in file and directory names)
TAG_REGEX='^[A-Za-z0-9._-]{1,100}$'
# Directory prefix of the agents of the entities managed in the ITSM
ITSM_PREFIX='itsm-'

TAGNAME=$1
FORCED=$2 # If set to "force", will force regeneration even if agent exists

usage() {
    echo "Usage: $0 <tagname|all|untagged> [force]"
    echo "  <tagname> : Tag name for which to generate the agent"
    echo "  all       : Generate the untagged agent, the agents of the active Medulla"
    echo "              entities and the agents of the entities of the attached ITSM"
    echo "  untagged  : Generate only the untagged agent (root entity)"
    echo "  [force]   : If set to 'force', will force regeneration even if agent exists"
    exit 1
}

[[ -z "${TAGNAME}" ]] && usage

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

# ini_get <file> <section> <key> [default] : reads <file>.local first, then <file>
ini_get() {
    local file=$1 section=$2 key=$3 default=$4 value
    for f in "${file}.local" "${file}"; do
        [[ -f "${f}" ]] || continue
        value=$(crudini --get "${f}" "${section}" "${key}" 2> /dev/null)
        if [[ -n "${value}" ]]; then
            echo "${value}"
            return
        fi
    done
    echo "${default}"
}

# Decodes the MMC obfuscated password format: {base64}xxxx
decode_password() {
    local value=$1
    if [[ "${value}" =~ ^\{base64\}(.+)$ ]]; then
        echo "${BASH_REMATCH[1]}" | base64 -d
    else
        echo "${value}"
    fi
}

# write_mysql_cnf <file> <host> <port> <user> <password>
# Credentials are passed through a 600 file instead of the command line
write_mysql_cnf() {
    local pass=${5//\\/\\\\}
    pass=${pass//\"/\\\"}
    (
        umask 077
        cat > "$1" << EOF
[client]
host="$2"
port=$3
user="$4"
password="${pass}"
EOF
    )
}

# add_ssl_options <cnf file> <ini file> <section>
# Adds the SSL options of the Medulla configuration (dbsslenable, dbsslca,
# dbsslcert, dbsslkey) to a MySQL client option file
add_ssl_options() {
    local cnf=$1 ini=$2 section=$3 enable ca cert key
    enable=$(ini_get "${ini}" "${section}" dbsslenable 0)
    case ${enable,,} in
        1|yes|true|on) ;;
        *) return 0 ;;
    esac
    ca=$(ini_get "${ini}" "${section}" dbsslca)
    cert=$(ini_get "${ini}" "${section}" dbsslcert)
    key=$(ini_get "${ini}" "${section}" dbsslkey)
    {
        # MariaDB client: "ssl" ; MySQL 8 client: "ssl-mode"
        if mysql --version 2> /dev/null | grep -qi mariadb; then
            echo "ssl"
        elif [[ -n ${ca} ]]; then
            echo "ssl-mode=VERIFY_CA"
        else
            echo "ssl-mode=REQUIRED"
        fi
        [[ -n ${ca} ]] && echo "ssl-ca=\"${ca}\""
        [[ -n ${cert} ]] && echo "ssl-cert=\"${cert}\""
        [[ -n ${key} ]] && echo "ssl-key=\"${key}\""
    } >> "${cnf}"
    local f
    for f in "${ca}" "${cert}" "${key}"; do
        [[ -n ${f} && ! -r ${f} ]] && echo "WARNING: SSL file ${f} (${ini} [${section}]) not readable"
    done
    SSL_INFO=", SSL"
    return 0
}

TMPDIR_GEN=$(mktemp -d)
ADMIN_CNF=${TMPDIR_GEN}/admin.cnf
ITSM_CNF=${TMPDIR_GEN}/itsm.cnf

cleanup() {
    # generate-pulse-agent.sh stores the last options (including the last
    # inventory tag) in .generation_options and reuses them on next run:
    # make sure the stored options never keep an entity tag.
    if [[ -f ${CLIENTS}/.generation_options ]]; then
        sed -i -E 's/[[:space:]]*--inventory-tag=[^[:space:]]*//g' ${CLIENTS}/.generation_options
    fi
    rm -rf "${TMPDIR_GEN}"
}
trap cleanup EXIT

admin_sql() {
    mysql --defaults-file="${ADMIN_CNF}" -D "${ADMIN_DBNAME}" -NBse "$1"
}

itsm_sql() {
    mysql --defaults-file="${ITSM_CNF}" -D "${ITSM_DBNAME}" -NBse "$1"
}

# Removes the files generated for a tag from the temporary directories.
# The untagged agent files (no tag suffix) are never touched.
clean_tagged_files() {
    local tag=$1
    rm -f ${CLIENTS}/win/Medulla-Agent-windows-*-"${tag}".exe
    rm -f ${CLIENTS}/lin/Medulla-Agent-linux-*-"${tag}".sh
    rm -f ${CLIENTS}/mac/Medulla-Agent-mac-*-"${tag}".pkg
    rm -f ${CLIENTS}/mac/Medulla-Agent-mac-*-"${tag}".dmg
}

# move_agent <source glob> <destination>
move_agent() {
    local src
    src=$(ls -1t $1 2> /dev/null | head -n1)
    if [[ -n "${src}" && -f "${src}" ]]; then
        mv -f "${src}" "$2"
        chown syncthing:nogroup "$2"
        chmod 666 "$2"
        return 0
    fi
    return 1
}

# needs_regen <windows agent> <linux agent> <macOS agent> <macOS attempt marker>
# Returns 0 when the agents must be (re)generated:
#   - forced, or
#   - the Windows or Linux agent is missing or older than agentversion, or
#   - the macOS agent is missing or older than agentversion, unless its build
#     already failed since the last agentversion change (marker): a server that
#     cannot build the macOS agent does not regenerate everything at each run.
needs_regen() {
    local win=$1 lin=$2 mac=$3 marker=$4
    [[ "${FORCED}" == "force" ]] && return 0
    if [[ ! -e "${win}" || ! -e "${lin}" || "${win}" -ot "${AGENTVERSION_FILE}" || "${lin}" -ot "${AGENTVERSION_FILE}" ]]; then
        return 0
    fi
    if [[ ! -e "${mac}" || "${mac}" -ot "${AGENTVERSION_FILE}" ]]; then
        if [[ ! -e "${marker}" || "${marker}" -ot "${AGENTVERSION_FILE}" ]]; then
            return 0
        fi
    fi
    return 1
}

# ---------------------------------------------------------------------------
# Untagged agent (root entity)
# ---------------------------------------------------------------------------
generate_untagged_agent() {
    echo "# Processing untagged agent (root entity)"
    local win_latest=${CLIENTS}/win/Medulla-Agent-windows-FULL-latest.exe
    local lin_latest=${CLIENTS}/lin/Medulla-Agent-linux-MINIMAL-latest.sh
    local mac_latest=${CLIENTS}/mac/Medulla-Agent-mac-arm64-latest.pkg
    local mac_marker=${CLIENTS}/mac/.medulla-mac-attempt
    if needs_regen "${win_latest}" "${lin_latest}" "${mac_latest}" "${mac_marker}"; then
        # An explicit empty tag is required: without it, generate-pulse-agent.sh
        # would reuse the tag of the last tagged generation (.generation_options)
        ${CLIENTS}/generate-pulse-agent.sh --inventory-tag= >> "${LOGFILE}" 2>&1
        local gen_status=$?
        if [[ ! -e "${win_latest}" || ! -e "${lin_latest}" || "${win_latest}" -ot "${AGENTVERSION_FILE}" ]]; then
            echo "ERROR: Unable to generate the untagged agent (status ${gen_status}), see ${LOGFILE}"
            return 1
        fi
        if [[ ! -e "${mac_latest}" || "${mac_latest}" -ot "${AGENTVERSION_FILE}" ]]; then
            touch "${mac_marker}"
            echo "WARNING: macOS untagged agent not generated (status ${gen_status}), see ${LOGFILE}"
        else
            rm -f "${mac_marker}"
        fi
        echo "Untagged agent generated"
    else
        echo "Untagged agent is up to date"
    fi
    return 0
}

# ---------------------------------------------------------------------------
# ITSM entities (GLPI / ITSM-NG) - read only
# ---------------------------------------------------------------------------
ITSM_OK=0
# Returns 0 if an ITSM database is configured and reachable
init_itsm() {
    [[ ${ITSM_OK} -eq 1 ]] && return 0
    [[ -f "${ITSM_INI}" || -f "${ITSM_INI}.local" ]] || return 1
    [[ "$(ini_get "${ITSM_INI}" main disable 0)" == "1" ]] && return 1
    local host port user pass
    host=$(ini_get "${ITSM_INI}" main dbhost localhost)
    port=$(ini_get "${ITSM_INI}" main dbport 3306)
    user=$(ini_get "${ITSM_INI}" main dbuser mmc)
    pass=$(decode_password "$(ini_get "${ITSM_INI}" main dbpasswd)")
    ITSM_DBNAME=$(ini_get "${ITSM_INI}" main dbname glpi)
    write_mysql_cnf "${ITSM_CNF}" "${host}" "${port}" "${user}" "${pass}"
    SSL_INFO=""
    add_ssl_options "${ITSM_CNF}" "${ITSM_INI}" main
    local err
    if ! err=$(itsm_sql "SELECT 1 FROM glpi_entities LIMIT 1;" 2>&1 > /dev/null); then
        echo "WARNING: ITSM database ${ITSM_DBNAME}@${host} not reachable (user ${user}${SSL_INFO}), ITSM entities ignored: ${err}"
        return 1
    fi
    ITSM_OK=1
    return 0
}

# list_itsm_tags : prints the tags of the ITSM entities that are not managed by
# Medulla (absent from saas_organisations, by entity id and by tag)
list_itsm_tags() {
    local -A saas_ids saas_tags
    local id tag
    while IFS=$'\t' read -r id tag; do
        [[ -n "${id}" ]] && saas_ids[${id}]=1
        [[ -n "${tag}" ]] && saas_tags[${tag}]=1
    done < <(admin_sql "SELECT entity_id, tag_name FROM saas_organisations;")

    local no_tag
    no_tag=$(itsm_sql "SELECT COUNT(*) FROM glpi_entities WHERE id > 0 AND (tag IS NULL OR tag = '');")
    if [[ "${no_tag}" -gt 0 ]]; then
        echo "WARNING: ${no_tag} ITSM entit(y/ies) without tag: no agent generated for them (set the 'tag' field of the entity in the ITSM)" >&2
    fi

    while IFS=$'\t' read -r id tag; do
        [[ -z "${id}" ]] && continue
        [[ -n "${saas_ids[${id}]}" || -n "${saas_tags[${tag}]}" ]] && continue
        if [[ ! "${tag}" =~ ${TAG_REGEX} ]]; then
            echo "WARNING: ITSM entity ${id}: tag '${tag}' not supported (expected ${TAG_REGEX}), skipped" >&2
            continue
        fi
        echo "${tag}"
    done < <(itsm_sql "SELECT id, tag FROM glpi_entities
                       WHERE id > 0 AND tag IS NOT NULL AND tag <> ''
                       ORDER BY id;") | sort -u
}

# remove_orphan_itsm_dirs <tags...> : removes the itsm-<tag> directories whose
# tag no longer exists in the ITSM (entity deleted or tag changed)
remove_orphan_itsm_dirs() {
    local -A keep
    local t dir name
    for t in "$@"; do keep[${t}]=1; done
    for dir in "${DEST}/${ITSM_PREFIX}"*; do
        [[ -d "${dir}" ]] || continue
        name=$(basename "${dir}")
        t=${name#"${ITSM_PREFIX}"}
        [[ "${t}" =~ ${TAG_REGEX} ]] || continue
        if [[ -z "${keep[${t}]}" ]]; then
            rm -rf -- "${DEST:?}/${name}"
            echo "Removed agent of tag ${t} (no longer in the ITSM)"
        fi
    done
}

# ---------------------------------------------------------------------------
# Tagged agent
# ---------------------------------------------------------------------------
# generate_tagged_agent <tag> <directory name under DEST>
generate_tagged_agent() {
    local tag_name=$1 dir_name=$2
    echo "# Processing tag: ${tag_name}"
    if [[ ! "${tag_name}" =~ ${TAG_REGEX} ]]; then
        echo "ERROR: invalid tag ${tag_name}, skipped"
        return 1
    fi
    if [[ ! "${dir_name}" =~ ${TAG_REGEX} && ! "${dir_name}" =~ ^${ITSM_PREFIX}[A-Za-z0-9._-]{1,100}$ ]]; then
        echo "ERROR: invalid directory for tag ${tag_name}"
        return 1
    fi
    local out=${DEST}/${dir_name}
    clean_tagged_files "${tag_name}"
    if [[ ! -d ${out} ]]; then
        mkdir -p "${out}"
        chmod 755 "${out}"
    fi
    local win=${out}/Medulla-Agent-windows-FULL-latest.exe
    local lin=${out}/Medulla-Agent-linux-MINIMAL-latest.sh
    local mac=${out}/Medulla-Agent-mac-arm64-latest.pkg
    local mac_marker=${out}/.medulla-mac-attempt
    if needs_regen "${win}" "${lin}" "${mac}" "${mac_marker}"; then
        ${CLIENTS}/generate-pulse-agent.sh --inventory-tag="${tag_name}" >> "${LOGFILE}" 2>&1
        local gen_status=$?
        # generate-pulse-agent.sh builds Windows, Linux then macOS: its status is
        # the macOS one. Each agent is kept when it was built.
        local built=0
        move_agent "${CLIENTS}/win/Medulla-Agent-windows-FULL-*-${tag_name}.exe" "${win}" && built=$((built + 1))
        move_agent "${CLIENTS}/lin/Medulla-Agent-linux-MINIMAL-*-${tag_name}.sh" "${lin}" && built=$((built + 1))
        if [[ ${built} -eq 0 ]]; then
            echo "ERROR: Unable to generate agent for tag ${tag_name} (status ${gen_status}), see ${LOGFILE}"
            clean_tagged_files "${tag_name}"
            return 1
        fi
        [[ ${built} -lt 2 ]] && echo "WARNING: Windows or Linux agent missing for tag ${tag_name}, see ${LOGFILE}"
        if move_agent "${CLIENTS}/mac/Medulla-Agent-mac-arm64-*-${tag_name}.pkg" "${mac}"; then
            rm -f "${mac_marker}"
        else
            touch "${mac_marker}"
            echo "WARNING: macOS agent not generated for tag ${tag_name} (status ${gen_status}), previous one kept"
        fi
        echo "Agent for tag ${tag_name} generated"
    else
        echo "Agent for tag ${tag_name} is up to date"
    fi
    clean_tagged_files "${tag_name}"
    return 0
}

# dl_tag of an active Medulla entity (empty if none)
medulla_dl_tag() {
    admin_sql "SELECT dl_tag FROM saas_organisations WHERE tag_name = '$1' AND is_active = 1 LIMIT 1;"
}

# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

# Only one generation at a time (cron + generation triggered from the web
# interface share the same working directory)
exec 9> "${LOCKFILE}"
if ! flock -w 3600 9; then
    echo "ERROR: another generation is still running"
    exit 1
fi

# Medulla database: same credentials as mmc-agent (admin.ini), xmppmaster.ini as fallback
DB_INI=${ADMIN_INI}
[[ -f ${ADMIN_INI} || -f ${ADMIN_INI}.local ]] || DB_INI=${XMPP_INI}
DBHOST=$(ini_get "${DB_INI}" database dbhost localhost)
DBPORT=$(ini_get "${DB_INI}" database dbport 3306)
DBUSER=$(ini_get "${DB_INI}" database dbuser mmc)
DBPASS=$(decode_password "$(ini_get "${DB_INI}" database dbpasswd)")
[[ ${DB_INI} == "${ADMIN_INI}" ]] && ADMIN_DBNAME=$(ini_get "${ADMIN_INI}" database dbname admin)
write_mysql_cnf "${ADMIN_CNF}" "${DBHOST}" "${DBPORT}" "${DBUSER}" "${DBPASS}"
SSL_INFO=""
add_ssl_options "${ADMIN_CNF}" "${DB_INI}" database
if ! admin_sql "SELECT 1 FROM saas_organisations LIMIT 1;" > /dev/null; then
    echo "ERROR: Medulla database ${ADMIN_DBNAME}@${DBHOST} not reachable (user ${DBUSER}${SSL_INFO}, credentials from ${DB_INI}[.local])"
    exit 1
fi

# Truncate log file
: > "${LOGFILE}"

# Print date
echo "## Date: $(date)"

exit_status=0
case "${TAGNAME}" in
    all)
        # 1. Untagged agent, always
        generate_untagged_agent || exit_status=1
        # 2. Active entities managed by Medulla
        for tag_name in $(admin_sql "SELECT tag_name FROM saas_organisations WHERE is_active = 1;"); do
            generate_tagged_agent "${tag_name}" "$(medulla_dl_tag "${tag_name}")" || exit_status=1
        done
        # 3. Entities managed in the attached ITSM
        if init_itsm; then
            echo "# Reading ITSM entities (${ITSM_DBNAME})"
            mapfile -t itsm_tags < <(list_itsm_tags)
            for tag_name in "${itsm_tags[@]}"; do
                generate_tagged_agent "${tag_name}" "${ITSM_PREFIX}${tag_name}" || exit_status=1
            done
            # Only when the ITSM answered: never remove agents on a connection failure
            remove_orphan_itsm_dirs "${itsm_tags[@]}"
        fi
        ;;
    untagged|root)
        generate_untagged_agent || exit_status=1
        ;;
    *)
        if [[ ! "${TAGNAME}" =~ ${TAG_REGEX} ]]; then
            echo "ERROR: invalid tag ${TAGNAME}"
            exit 1
        fi
        dir_name=$(medulla_dl_tag "${TAGNAME}")
        if [[ -z "${dir_name}" ]] && init_itsm && list_itsm_tags 2> /dev/null | grep -qxF -- "${TAGNAME}"; then
            dir_name=${ITSM_PREFIX}${TAGNAME}
        fi
        if [[ -z "${dir_name}" ]]; then
            echo "ERROR: Tag ${TAGNAME} does not exist or is not active"
            exit 1
        fi
        # Never leave the root entity without agent
        if [[ ! -e ${CLIENTS}/win/Medulla-Agent-windows-FULL-latest.exe ]]; then
            generate_untagged_agent || exit_status=1
        fi
        generate_tagged_agent "${TAGNAME}" "${dir_name}" || exit_status=1
        ;;
esac

exit ${exit_status}
