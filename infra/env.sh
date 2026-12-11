# Source from a macOS shell. Does not start a VM, download, or log in.
export PATH="/opt/homebrew/bin:$PATH"
export DOCKER_CONTEXT=colima-earshot
export QNX_SDP="$HOME/qnx800"
export QNX_LICENSE=/Users/vasu/Desktop/Earshot/infra/state/license
export QNX_HVF_HOME=/Users/vasu/Desktop/Earshot/infra/qnx-hvf-runtime
export QNX_HVF_IMAGE=earshot-qnx-host:22.04
if [ -f /Users/vasu/Desktop/Earshot/infra/state/ssh/guest.pub ]; then
  export QNX_HVF_SSH_KEY=/Users/vasu/Desktop/Earshot/infra/state/ssh/guest.pub
fi
export PATH="/Users/vasu/Desktop/Earshot/infra/vendor/qnx-hvf/bin:$QNX_HVF_HOME/install/bin:$PATH"
