#!/bin/bash
# -*- coding:Utf-8; -*
# SPDX-FileCopyrightText: 2024-2026 Medulla / Natsu, http://www.medulla-tech.io
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Get the certificate this server signs the agent client parameters with.
# Creates the key and the CSR if needed, then requests the certificate from the
# Medulla certificates service when it is missing, invalid or ends within 30 days.
# Exits with 0 when a valid certificate is installed.

PARAMETERS_DIR=/etc/medulla/parameters
PARAMETERS_ROOT=/var/lib/pulse2/clients/parameters-root.crt
PARAMETERS_SERVICE=https://signer.medulla-tech.io
AGENT_CONF=/var/lib/pulse2/clients/config/agentconf.ini
LOADUPDATES_CONF=/etc/pulse-xmpp-agent-substitute/loadupdates.ini.local

PARAMETERS_SERVER=$(crudini --get ${AGENT_CONF}.local configuration_server confserver 2> /dev/null \
    || crudini --get ${AGENT_CONF} configuration_server confserver 2> /dev/null)
if [[ ! "${PARAMETERS_SERVER}" =~ ^[A-Za-z0-9][A-Za-z0-9.-]*$ ]]; then
    echo "[x] Cannot read the server name in ${AGENT_CONF}."
    exit 1
fi

mkdir -p ${PARAMETERS_DIR}
chmod 700 ${PARAMETERS_DIR}
if [ ! -f ${PARAMETERS_DIR}/server.key ]; then
    (umask 077; openssl genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:3072 -out ${PARAMETERS_DIR}/server.key) &> /dev/null
fi
if [ ! -f ${PARAMETERS_DIR}/server.key ]; then
    echo "[x] Error creating the signing key ${PARAMETERS_DIR}/server.key."
    exit 1
fi

PARAMETERS_REQUEST=""
if ! { openssl verify -CAfile ${PARAMETERS_ROOT} -untrusted ${PARAMETERS_DIR}/server.crt ${PARAMETERS_DIR}/server.crt &> /dev/null \
        && openssl x509 -in ${PARAMETERS_DIR}/server.crt -noout -checkend 2592000 &> /dev/null; }; then
    if [ ! -f ${PARAMETERS_DIR}/server.csr ]; then
        openssl req -new -key ${PARAMETERS_DIR}/server.key -subj "/CN=${PARAMETERS_SERVER}" -out ${PARAMETERS_DIR}/server.csr &> /dev/null \
            && chmod 644 ${PARAMETERS_DIR}/server.csr
    fi
    PARAMETERS_ID=$(crudini --get ${LOADUPDATES_CONF} parameters server_id 2> /dev/null)
    PARAMETERS_KEY=$(crudini --get ${LOADUPDATES_CONF} parameters key 2> /dev/null)
    if [ ! -f ${PARAMETERS_DIR}/server.csr ]; then
        PARAMETERS_REQUEST="error creating ${PARAMETERS_DIR}/server.csr"
    elif [ -z "${PARAMETERS_ID}" ] || [ -z "${PARAMETERS_KEY}" ]; then
        PARAMETERS_REQUEST="no server_id or key in ${LOADUPDATES_CONF}"
    else
        echo "[=] Requesting the certificate of ${PARAMETERS_SERVER} from the Medulla certificates service..."
        PARAMETERS_WORK=$(mktemp -d)
        # The service answers within a few minutes: med-sign1 signs the requests every minute
        for attempt in $(seq 1 12); do
            PARAMETERS_TIME=$(date +%s)
            PARAMETERS_SIGNATURE=$(printf '%s\n%s\n%s\n%s\n%s' "${PARAMETERS_ID}" POST /v1/certificate "${PARAMETERS_TIME}" \
                "$(sha256sum ${PARAMETERS_DIR}/server.csr | cut -d' ' -f1)" \
                | openssl dgst -sha256 -hmac "${PARAMETERS_KEY}" | awk '{print $NF}')
            curl -s --max-time 30 -o ${PARAMETERS_WORK}/answer.json -X POST --data-binary @${PARAMETERS_DIR}/server.csr \
                -H "X-Medulla-Server: ${PARAMETERS_ID}" -H "X-Medulla-Timestamp: ${PARAMETERS_TIME}" \
                -H "X-Medulla-Signature: ${PARAMETERS_SIGNATURE}" ${PARAMETERS_SERVICE}/v1/certificate
            PARAMETERS_REQUEST=$(python3 - ${PARAMETERS_WORK} <<'PYTHON'
import base64, json, os, sys
work = sys.argv[1]
try:
    with open(os.path.join(work, "answer.json")) as content:
        answer = json.load(content)
except (OSError, ValueError):
    print("no answer from the service")
    sys.exit()
if answer.get("status") != "signed":
    print(answer.get("status", "unknown answer") + (": " + answer["error"] if answer.get("error") else ""))
    sys.exit()
with open(os.path.join(work, "server.crt"), "w") as content:
    content.write(answer["certificate"])
with open(os.path.join(work, "revocations.json"), "w") as content:
    content.write(answer["revocations"])
with open(os.path.join(work, "revocations.sig"), "wb") as content:
    content.write(base64.b64decode(answer["revocations_signature"]))
print("signed")
PYTHON
)
            [ "${PARAMETERS_REQUEST}" = "pending" ] || break
            sleep 20
        done
        if [ "${PARAMETERS_REQUEST}" = "signed" ]; then
            openssl x509 -in ${PARAMETERS_ROOT} -noout -pubkey > ${PARAMETERS_WORK}/root.pem
            if [ "$(openssl x509 -in ${PARAMETERS_WORK}/server.crt -noout -pubkey 2> /dev/null)" != "$(openssl pkey -in ${PARAMETERS_DIR}/server.key -pubout 2> /dev/null)" ] \
                || ! openssl verify -CAfile ${PARAMETERS_ROOT} -untrusted ${PARAMETERS_WORK}/server.crt ${PARAMETERS_WORK}/server.crt &> /dev/null \
                || ! openssl dgst -sha256 -verify ${PARAMETERS_WORK}/root.pem -signature ${PARAMETERS_WORK}/revocations.sig ${PARAMETERS_WORK}/revocations.json &> /dev/null; then
                PARAMETERS_REQUEST="the certificate or the revocation list received is not valid"
            else
                chmod 644 ${PARAMETERS_WORK}/server.crt ${PARAMETERS_WORK}/revocations.json ${PARAMETERS_WORK}/revocations.sig
                mv -f ${PARAMETERS_WORK}/server.crt ${PARAMETERS_WORK}/revocations.json ${PARAMETERS_WORK}/revocations.sig ${PARAMETERS_DIR}/
                PARAMETERS_REQUEST=""
            fi
        fi
        rm -rf ${PARAMETERS_WORK}
    fi
fi

if [ ! -f ${PARAMETERS_DIR}/server.crt ]; then
    echo "[!] No certificate for ${PARAMETERS_SERVER} (${PARAMETERS_REQUEST}). Run this script again later, or send ${PARAMETERS_DIR}/server.csr to the Medulla support."
    exit 1
elif [ "$(openssl x509 -in ${PARAMETERS_DIR}/server.crt -noout -pubkey 2> /dev/null)" != "$(openssl pkey -in ${PARAMETERS_DIR}/server.key -pubout 2> /dev/null)" ]; then
    echo "[x] ${PARAMETERS_DIR}/server.crt does not match ${PARAMETERS_DIR}/server.key."
    exit 1
elif ! openssl verify -CAfile ${PARAMETERS_ROOT} -untrusted ${PARAMETERS_DIR}/server.crt ${PARAMETERS_DIR}/server.crt &> /dev/null; then
    echo "[x] ${PARAMETERS_DIR}/server.crt is not signed by the Medulla parameters root or has expired."
    exit 1
elif [ ! -f ${PARAMETERS_DIR}/revocations.json ] || [ ! -f ${PARAMETERS_DIR}/revocations.sig ]; then
    echo "[x] The revocation list is missing in ${PARAMETERS_DIR}."
    exit 1
fi
if [ -n "${PARAMETERS_REQUEST}" ]; then
    echo "[!] Certificate of ${PARAMETERS_SERVER} not renewed: ${PARAMETERS_REQUEST}."
fi
echo "[v] Certificate of ${PARAMETERS_SERVER} valid until $(openssl x509 -in ${PARAMETERS_DIR}/server.crt -noout -enddate | cut -d= -f2)."
exit 0
