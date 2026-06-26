#!/usr/bin/env bash
set -euo pipefail

if [ -z "${SITE_NAME:-}" ]; then
  echo "SITE_NAME is required to configure ERPNext API credentials." >&2
  exit 1
fi

SITE_DIR="/home/frappe/frappe-bench/sites/${SITE_NAME}"
READY_FILE="${SITE_DIR}/.erp_api_credentials_ready"
if [ ! -f "${SITE_DIR}/site_config.json" ]; then
  echo "ERPNext site config not found at ${SITE_DIR}/site_config.json; cannot configure API credentials." >&2
  exit 1
fi

rm -f "${READY_FILE}"

if [ -z "${ERPNEXT_API_KEY:-}" ] || [ -z "${ERPNEXT_API_SECRET:-}" ]; then
  echo "ERPNext API credentials not provided; simulator ERP integration will use mock mode."
  touch "${READY_FILE}"
  exit 0
fi

export ERPNEXT_API_KEY ERPNEXT_API_SECRET

cd /home/frappe/frappe-bench
mkdir -p /home/frappe/logs
mkdir -p "/home/frappe/frappe-bench/${SITE_NAME}/logs"

env/bin/python <<'PY'
import os

import frappe
from frappe.utils.password import get_decrypted_password, set_encrypted_password


frappe.init(site=os.environ["SITE_NAME"], sites_path="/home/frappe/frappe-bench/sites")
frappe.connect()
try:
    frappe.db.set_value("User", "Administrator", "api_key", os.environ["ERPNEXT_API_KEY"])
    set_encrypted_password("User", "Administrator", os.environ["ERPNEXT_API_SECRET"], "api_secret")
    frappe.db.commit()
    stored_key = frappe.db.get_value("User", "Administrator", "api_key")
    stored_secret = get_decrypted_password("User", "Administrator", fieldname="api_secret")
    if stored_key != os.environ["ERPNEXT_API_KEY"] or stored_secret != os.environ["ERPNEXT_API_SECRET"]:
        raise RuntimeError("ERPNext API credentials verification failed")
    frappe.clear_cache(user="Administrator")
finally:
    frappe.destroy()
PY

touch "${READY_FILE}"
echo "ERPNext API credentials configured for Administrator."
