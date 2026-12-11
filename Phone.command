#!/bin/bash
set -eu
cd "$(dirname "$0")"
exec hearing/.venv/bin/python bridge/phone.py
