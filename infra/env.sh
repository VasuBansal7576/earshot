# Source from bash or zsh on macOS. No login, VM boot or downloads.
if [ -n "${ZSH_VERSION:-}" ]; then
  earshot_source=${(%):-%x}
elif [ -n "${BASH_VERSION:-}" ]; then
  earshot_source=${BASH_SOURCE[0]}
else
  earshot_source=infra/env.sh
fi
earshot_infra=$(cd "$(dirname "$earshot_source")" && pwd)
export DOCKER_CONTEXT=colima-earshot
export QNX_SDP="$HOME/qnx800"
export QNX_LICENSE="$earshot_infra/state/license"
export QNX_HVF_HOME="$earshot_infra/qnx-hvf-runtime"
export QNX_HVF_IMAGE=earshot-qnx-host:22.04
if [ -f "$earshot_infra/state/ssh/guest.pub" ]; then
  export QNX_HVF_SSH_KEY="$earshot_infra/state/ssh/guest.pub"
fi
export PATH="$earshot_infra/vendor/qnx-hvf/bin:$QNX_HVF_HOME/install/bin:/opt/homebrew/bin:$PATH"
unset earshot_source earshot_infra
