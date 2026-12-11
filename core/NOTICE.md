NAL-R prescription and demo profile audiograms follow the MIT-licensed
PyClarity toolkit, through the local hearing/nalr_reference.py and
hearing/profiles.json references. Clarity revision:
9df6486fb0bddc7619b3b99f1b3a5c72c109a3ec. Copyright and licence:
LICENSE-clarity.txt. The 16 kHz FIR design and four-band compressor here are
independent C implementations; compressor equivalence to PyClarity is not claimed.

Evaluation audio and synthesis are read from the sibling world/ directory.
Original source attributions remain in each world/out/eval/*/scene.json.
The output WAV remains derived from those attributed inputs.

The optional reference path in fit.c adapts the PyClarity 0.9.0 NAL-R FIR
design, crossover routing and QMUL dynamics at 16 kHz. Coefficients come
from hearing/reference_filters.py. See LICENSE-clarity.txt. The original
demonstration path remains selectable and retains its own compressor.
