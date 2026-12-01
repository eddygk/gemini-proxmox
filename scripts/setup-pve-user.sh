#!/usr/bin/env bash
# ==============================================================================
# Setup Least-Privilege Proxmox VE Service User and API Token
# Run directly on your Proxmox VE node shell as root:
#   curl -sSL <raw-url>/setup-pve-user.sh | bash
#   or: bash scripts/setup-pve-user.sh
# ==============================================================================
set -euo pipefail

ROLE_NAME="MCPUniversalOps"
USER_NAME="mcp-operator"
REALM="pve"
FULL_USER="${USER_NAME}@${REALM}"
TOKEN_NAME="operator"
# The nine privileges the gateway's tools use. No deletion, snapshot rollback (VM.Snapshot.Rollback)
# or node power (Sys.PowerMgmt) privileges: reboot_pve_hypervisor stays unusable unless you add Sys.PowerMgmt yourself.
PRIVS="VM.Audit VM.PowerMgmt VM.Snapshot VM.Backup VM.Config.CPU VM.Config.Memory Sys.Audit Datastore.Audit Datastore.AllocateSpace"

echo "======================================================================"
echo "  Proxmox VE Universal MCP & Meta Muse RBAC Provisioner"
echo "======================================================================"

# 1. Create the least-privilege role
if pveum role list | grep -qw "$ROLE_NAME"; then
    echo "[-] Role '$ROLE_NAME' already exists. Updating privileges..."
    pveum role modify "$ROLE_NAME" --privs "$PRIVS"
else
    echo "[+] Creating least-privilege role '$ROLE_NAME'..."
    pveum role add "$ROLE_NAME" --privs "$PRIVS"
fi

# 2. Create dedicated service user
if pveum user list | grep -qw "$FULL_USER"; then
    echo "[-] User '$FULL_USER' already exists."
else
    echo "[+] Creating dedicated service user '$FULL_USER'..."
    pveum user add "$FULL_USER" --comment "Universal MCP & Meta Muse Gateway Service User"
fi

# 3. Create API Token with privilege separation (never replaces an existing token: that would break a running gateway)
TOKEN_SECRET=""
if pveum user token list "$FULL_USER" --output-format json 2>/dev/null | grep -q "\"tokenid\":\"$TOKEN_NAME\""; then
    echo "[-] Token '$FULL_USER!$TOKEN_NAME' already exists; keeping it. To rotate it, delete it yourself and re-run:"
    echo "    pveum user token delete $FULL_USER $TOKEN_NAME"
else
    echo "[+] Generating API token '$TOKEN_NAME' for '$FULL_USER'..."
    # pveum user token add prints the token value only once
    TOKEN_OUTPUT=$(pveum user token add "$FULL_USER" "$TOKEN_NAME" --privsep 1 --output-format json-pretty)
    TOKEN_SECRET=$(echo "$TOKEN_OUTPUT" | grep -o '"value": "[^"]*' | cut -d'"' -f4)
fi

# 4. Grant the role on / to the user AND the token. With privsep=1 a token holds only the permissions
#    granted to it directly (intersected with the user's), so a token without its own ACL can do nothing.
echo "[+] Granting '$ROLE_NAME' on / to the user and the token..."
pveum acl modify / --users "$FULL_USER" --roles "$ROLE_NAME"
pveum acl modify / --tokens "$FULL_USER!$TOKEN_NAME" --roles "$ROLE_NAME"

echo ""
echo "======================================================================"
echo "  Proxmox VE RBAC Setup Complete!"
echo "======================================================================"
echo "Proxmox User ID:         $FULL_USER"
echo "Proxmox Token Name:      $TOKEN_NAME"
echo "Proxmox Token Secret:    ${TOKEN_SECRET:-(unchanged: existing token kept)}"
echo ""
echo "Save these credentials securely! Pass them to the interactive setup wizard:"
echo "  python -m app.setup"
echo "======================================================================"
