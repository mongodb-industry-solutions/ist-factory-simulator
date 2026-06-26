#!/usr/bin/env bash
set -euo pipefail

if [ -z "${ERPNEXT_API_KEY:-}" ] || [ -z "${ERPNEXT_API_SECRET:-}" ]; then
  echo "ERPNext API credentials not provided; simulator ERP integration will use mock mode."
  exit 0
fi

if [ -z "${SITE_NAME:-}" ]; then
  echo "SITE_NAME is required to configure ERPNext API credentials." >&2
  exit 1
fi

SITE_DIR="/home/frappe/frappe-bench/sites/${SITE_NAME}"
if [ ! -f "${SITE_DIR}/site_config.json" ]; then
  echo "ERPNext site config not found at ${SITE_DIR}/site_config.json; cannot configure API credentials." >&2
  exit 1
fi

export ERPNEXT_API_KEY ERPNEXT_API_SECRET

cd /home/frappe/frappe-bench
mkdir -p /home/frappe/logs
mkdir -p "/home/frappe/frappe-bench/${SITE_NAME}/logs"

env/bin/python <<'PY'
import os

import frappe
from frappe.utils.password import set_encrypted_password


frappe.init(site=os.environ["SITE_NAME"], sites_path="/home/frappe/frappe-bench/sites")
frappe.connect()
try:
    frappe.db.set_value("User", "Administrator", "api_key", os.environ["ERPNEXT_API_KEY"])
    set_encrypted_password("User", "Administrator", os.environ["ERPNEXT_API_SECRET"], "api_secret")
    frappe.db.commit()
finally:
    frappe.destroy()
PY

echo "ERPNext API credentials configured for Administrator."
