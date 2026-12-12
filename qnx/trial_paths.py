"""Keep raw audio, published evidence and browser history separate for each trial."""
from dataclasses import dataclass
from pathlib import Path
import os

ROOT = Path(__file__).resolve().parents[1]


@dataclass(frozen=True)
class Trial:
    name: str
    spin_us: int
    conditions: str

    @property
    def evidence(self):
        return ROOT / 'docs/evidence/field' / self.folder

    @property
    def folder(self):
        return 'soak' if self.name == 'field' else self.name

    @property
    def captures(self):
        return ROOT / 'bridge/out' / ('endurance-' + self.name)

    @property
    def timeline(self):
        return ROOT / 'site/listen' / self.name


TRIALS = {
    'field': Trial('field', 250, 'Mixed use. Development, builds and browser checks on the Mac.'),
    'quiet': Trial('quiet', 1000, 'Dedicated run. No concurrent Earshot builds or browser checks.'),
    'local': Trial('local', 1000, 'Independent local reproduction. Host load is uncontrolled.'),
}


def selected():
    key = os.environ.get('EARSHOT_TRIAL', 'field')
    if key not in TRIALS:
        raise ValueError('EARSHOT_TRIAL must be field, quiet or local')
    return TRIALS[key]


def primary():
    """Select the published series explicitly, independent of shell variables."""
    choice = ROOT / 'docs/evidence/field/primary.txt'
    return TRIALS[choice.read_text().strip() if choice.exists() else 'field']
