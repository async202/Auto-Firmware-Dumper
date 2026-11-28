# Auto Firmware Dumper
It allows you to create ROM dumps using GitHub actions. It uses [DumprX](https://github.com/DumprX/DumprX) when creating dumps.

## Requirements
- ROM Link [gdrive]
- GitHub token (I will explain)
- Patience

## Instruction for use
- Go to the GitHub account settings. Create an access bucket there. Token type should be classic. Mark all the boxes. And copy the token immediately. Because you won't see again
- Fork this repository.
- Go to Settings of the forked repository.
- Then go to Secrets and Variables, and tap Action in dropdown choices.
- Tap New Repository Secrets;
Add this:
`GTOKEN`
`<paste here your token name>`
- Then tap Add Secrets.
- If actions are not enabled, enable them from settings.
- Go to: this repository > Actions > All workflows> Auto Firmware Dumper > Run workflows > Fill in the requested information.
- When the process is completed, you will have the following among your repositories: dump_`<brand>`_`<device>`. And if you've approved it, the repository of device trees you've approved. You will understand when you look.

## Small explanations and notes
- This project is licensed under the `Eclipse Public License 2.0`
- Any deficiencies or problems on the dump are caused by Stock ROM.
- I'm still developing it. But still good.
- If there is a capital letter in the device code name, do not write it that way. Make all letters lowercase.
- Report problems.
- Make sure you fill in the information correctly.
- It is imperative to enter all the desired information.
- Set the action entries to `Okay` for the trees you want to be loaded separately. If you don't want `I do not want`.
- 50MB and over files will be compressed or deleted. Reason: go maximum file head installation size 50MB. If that happens more, it will fail.

## SELinux compatibility

`gitlab.yml` applies `patches/selinux-legacy-partitions.patch` to the cloned
SELinux decompiler before running it. This supports reference branches before
`se_flags`/`flagging_macros` existed and dumps without a separate product or
system_ext CIL policy. Absent optional policies retain the inherited policy
environment and any available contexts; mandatory inputs still fail normally.
No empty input CIL files are added to the dump, and decompiler failures are not
suppressed. If the selected upstream version no longer accepts the patch, setup
fails explicitly so the integration can be reviewed.

Validated locally against Redmi Note 9 `merlin` V13.0.2.0.SJOMIXM / Android 12:
`lineage-19.0` and `lineage-23.2` references, including the latter's automatic
recovery policy processing. This validates conversion completion, not recovery
of the original vendor's exact source organization or macros.

Regression tests require the patched decompiler and its `ply` dependency:

```sh
CHECKPOLICY=/path/to/checkpolicy SECILC=/path/to/secilc \
PYTHONPATH=/path/to/patched-decompiler python3 scripts/test_selinux_compat.py
```

## Vendor dump layouts

Before preflight, `scripts/prepare_vendor_source.py` makes a private copy of the
DumprX output and normalizes it using extract-utils' own SAR/embedded-partition
helpers. The extractor therefore sees the same paths that preflight validated.
The original dump used for publication stays intact. Copying uses reflinks when
available and separate file data otherwise; it never hardlinks input files.
The temporary source is removed after successful extraction and metadata checks.

`scripts/vendor_preflight.py` resolves logical blob paths in standalone and
embedded layouts, preserving destinations, flags and hashes. Symlink aliases of
the same file are not ambiguous. Catalog entries such as `odm/...` and
`vendor/odm/...` are deduplicated after normalization. Distinct competing files
remain ambiguous; the existing large-mismatch guard stays enabled. The JSON
report records remaps, duplicates and missing entries.

Regression tests:

```sh
python3 scripts/test_vendor_preflight.py
PYTHONPATH=/path/to/android_tools_extract-utils python3 scripts/test_vendor_source.py
```

The integration test exercises preflight followed by actual extract-utils source
initialization and file copying, checks that paths survive its normalization,
and verifies that staging changes cannot alter the original dump.
