#!/usr/bin/env bash
# ==============================================================================
# WhatsQT Universal Installer & Desktop Runner Integration
# Sets up Docker backend & installs the client to desktop app runners (LXDE, XFCE, etc.)
# ==============================================================================

set -e

GREEN='\033[0;32m'
BLUE='\033[0;34m'
YELLOW='\033[1;33m'
CYAN='\033[0;36m'
RED='\033[0;31m'
NC='\033[0m' # No Color

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BIN_DIR="${HOME}/.local/bin"
APPS_DIR="${HOME}/.local/share/applications"
ICONS_SCALABLE_DIR="${HOME}/.local/share/icons/hicolor/scalable/apps"
ICONS_PNG_DIR="${HOME}/.local/share/icons/hicolor/128x128/apps"

run_docker() {
    if docker ps &>/dev/null; then
        docker "$@"
    elif sudo -n docker ps &>/dev/null; then
        sudo -n docker "$@"
    elif [ -n "${SUDO_PASSWORD}" ]; then
        echo "${SUDO_PASSWORD}" | sudo -S docker "$@"
    else
        sudo docker "$@"
    fi
}

run_compose() {
    if docker compose version &>/dev/null && docker ps &>/dev/null; then
        docker compose "$@"
    elif sudo -n docker compose version &>/dev/null; then
        sudo -n docker compose "$@"
    elif [ -n "${SUDO_PASSWORD}" ]; then
        echo "${SUDO_PASSWORD}" | sudo -S docker compose "$@"
    elif sudo docker compose version &>/dev/null 2>&1; then
        sudo docker compose "$@"
    elif command -v docker-compose &>/dev/null; then
        docker-compose "$@"
    fi
}

echo -e "${CYAN}======================================================${NC}"
echo -e "${CYAN}             WhatsQT Desktop Installer               ${NC}"
echo -e "${CYAN}======================================================${NC}"
echo -e "${BLUE}[*] Project directory:${NC} ${PROJECT_DIR}"

# 1. Check Docker & Container Setup
echo -e "\n${BLUE}[1/4] Checking Docker server container...${NC}"
if command -v docker &>/dev/null; then
    CONTAINER_STATUS=$(run_docker inspect -f '{{.State.Running}}' whatsqt-server 2>/dev/null || echo "not_found")
    
    if [ "${CONTAINER_STATUS}" = "true" ]; then
        echo -e "${GREEN}[✓] Docker container 'whatsqt-server' is already installed and running. Skipping container setup.${NC}"
    elif [ "${CONTAINER_STATUS}" = "false" ]; then
        echo -e "${YELLOW}[!] Docker container 'whatsqt-server' exists but is stopped. Starting container...${NC}"
        cd "${PROJECT_DIR}" && run_compose up -d
        echo -e "${GREEN}[✓] Docker container started successfully.${NC}"
    else
        echo -e "${YELLOW}[*] Docker container not found. Building and starting backend container...${NC}"
        cd "${PROJECT_DIR}"
        run_compose up -d --build
        echo -e "${GREEN}[✓] Docker container created and started.${NC}"
    fi
else
    echo -e "${YELLOW}[!] Docker is not installed or not in PATH. Please ensure Docker is running for the backend server.${NC}"
fi

# 2. Setup Python Virtual Environment & Dependencies
echo -e "\n${BLUE}[2/4] Setting up Python client environment...${NC}"
cd "${PROJECT_DIR}"

if [ ! -d "${PROJECT_DIR}/client/venv" ]; then
    echo -e "${BLUE}[*] Creating Python virtual environment in client/venv...${NC}"
    python3 -m venv "${PROJECT_DIR}/client/venv"
fi

echo -e "${BLUE}[*] Installing/verifying client dependencies...${NC}"
"${PROJECT_DIR}/client/venv/bin/pip" install -q --upgrade pip
if [ -f "${PROJECT_DIR}/client/requirements.txt" ]; then
    "${PROJECT_DIR}/client/venv/bin/pip" install -q -r "${PROJECT_DIR}/client/requirements.txt"
fi
echo -e "${GREEN}[✓] Python environment is ready.${NC}"

# 3. Install Wrapper Executable to ~/.local/bin
echo -e "\n${BLUE}[3/4] Installing executable launcher to ~/.local/bin...${NC}"
mkdir -p "${BIN_DIR}"
cat << LAUNCHER_EOF > "${BIN_DIR}/whatsqt"
#!/usr/bin/env bash
exec "${PROJECT_DIR}/run-client.sh" "\$@"
LAUNCHER_EOF
chmod +x "${BIN_DIR}/whatsqt"
echo -e "${GREEN}[✓] Launcher installed to ${BIN_DIR}/whatsqt${NC}"

# 4. Install Icons and Desktop Entry for Application Runners
echo -e "\n${BLUE}[4/4] Integrating with Desktop Runners (LXDE, XFCE, Rofi, Openbox)...${NC}"
mkdir -p "${ICONS_SCALABLE_DIR}" "${ICONS_PNG_DIR}" "${APPS_DIR}"

# Copy icons
if [ -f "${PROJECT_DIR}/assets/whatsqt.svg" ]; then
    cp "${PROJECT_DIR}/assets/whatsqt.svg" "${ICONS_SCALABLE_DIR}/whatsqt.svg"
fi
if [ -f "${PROJECT_DIR}/assets/whatsqt.png" ]; then
    cp "${PROJECT_DIR}/assets/whatsqt.png" "${ICONS_PNG_DIR}/whatsqt.png"
fi

# Create .desktop file
cat << DESKTOP_EOF > "${APPS_DIR}/whatsqt.desktop"
[Desktop Entry]
Version=1.0
Type=Application
Name=WhatsQT
GenericName=WhatsApp Desktop Client
Comment=Native lightweight Qt client for WhatsApp
Exec=${BIN_DIR}/whatsqt
Icon=whatsqt
Terminal=false
Categories=Network;Chat;InstantMessaging;Qt;
Keywords=WhatsApp;Chat;Messenger;WhatsQT;
StartupNotify=true
StartupWMClass=whatsqt
DESKTOP_EOF

chmod +x "${APPS_DIR}/whatsqt.desktop"

# Refresh desktop & icon databases if tools exist
if command -v update-desktop-database &>/dev/null; then
    update-desktop-database "${APPS_DIR}" &>/dev/null || true
fi
if command -v gtk-update-icon-cache &>/dev/null; then
    gtk-update-icon-cache -f -t "${HOME}/.local/share/icons/hicolor" &>/dev/null || true
fi

echo -e "${GREEN}[✓] Desktop entry created at ${APPS_DIR}/whatsqt.desktop${NC}"
echo -e "${GREEN}[✓] WhatsQT is now available in your Application Menu & Runners (LXDE runner, Rofi, dmenu, etc.)!${NC}"
echo -e "\n${CYAN}======================================================${NC}"
echo -e "${GREEN}             Installation Complete!                   ${NC}"
echo -e "${CYAN}======================================================${NC}"
echo -e "You can launch WhatsQT by:"
echo -e "  • Typing ${GREEN}whatsqt${NC} in your terminal / runner (Alt+F2 in LXDE)"
echo -e "  • Launching from your application menu under ${GREEN}Internet / Chat${NC}"
echo -e "  • Or running: ${GREEN}${PROJECT_DIR}/run-client.sh${NC}\n"
