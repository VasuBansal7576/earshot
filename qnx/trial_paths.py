"""Keep raw audio, published evidence and browser history separate for each trial."""
from dataclasses import dataclass
from pathlib import Path
import os
import re

ROOT = Path(__file__).resolve().parents[1]


@dataclass(frozen=True)
class Trial:
    name: str
    spin_us: int
    conditions: str
    base: Path = ROOT

    @property
    def evidence(self):
        return self.base / 'docs/evidence/field' / self.folder

    @property
    def folder(self):
        return 'soak' if self.name == 'field' else self.name

    @property
    def captures(self):
        return self.base / 'bridge/out' / ('endurance-' + self.name)

    @property
    def timeline(self):
        return self.base / 'site/listen' / self.name


TRIALS = {
    'field': Trial('field', 250, 'Mixed use. Development, builds and browser checks on the Mac.'),
    'quiet': Trial('quiet', 1000, 'Dedicated run. No concurrent Earshot builds or browser checks.'),
    'local': Trial('local', 1000, 'Independent local reproduction. Host load is uncontrolled.'),
}


def arm_experiment(name):
    """The optional engine cannot be used as the baseline of the 18 tests."""
    if not re.fullmatch(r'[0-9]{8}T[0-9]{6}\.[0-9]{6}Z-arm', name):
        raise ValueError('Expected a new timestamped Arm run directory')
    path = ROOT / 'bridge/out/native' / name
    if path.resolve() != path:
        raise ValueError('Experiment path must be inside the work tree')
    return Trial('arm', 1000, 'Dedicated single-core speech experiment on a private copy.', path)


def selected():
    key = os.environ.get('EARSHOT_TRIAL', 'field')
    if key == 'arm':
        return arm_experiment(os.environ.get('EARSHOT_ARM_CASE', ''))
    if key not in TRIALS:
        raise ValueError('EARSHOT_TRIAL must be field, quiet or local')
    return TRIALS[key]


def primary():
    """Select the published series explicitly, independent of shell variables."""
    choice = ROOT / 'docs/evidence/field/primary.txt'
    return TRIALS[choice.read_text().strip() if choice.exists() else 'field']
