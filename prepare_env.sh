#!/bin/bash
python3 -m venv ./python_venv
source ./python_venv/bin/activate
pip install pyinstaller

# VS code plugin
curl -fsSL https://deb.nodesource.com/setup_20.x | sudo -E bash -
sudo apt-get install -y nodejs npm

mkdir -p ~/.npm-global
npm config set prefix '~/.npm-global'
export PATH="$HOME/.npm-global/bin:$PATH"
source ~/.bashrc
npm install -g @vscode/vsce

