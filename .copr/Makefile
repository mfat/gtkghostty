# SPDX-License-Identifier: LGPL-2.1-or-later
# COPR's "make srpm": the sources come from the release the spec names.
srpm:
	dnf -y install rpmdevtools
	spectool -g -C $(outdir) packaging/fedora/gtkghostty.spec
	rpmbuild -bs --define "_sourcedir $(outdir)" --define "_srcrpmdir $(outdir)" packaging/fedora/gtkghostty.spec
