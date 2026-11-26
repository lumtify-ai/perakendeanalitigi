"""Ortak fikstürler. `veri` işaretli testler gerçek v4 verisini okur (`PERAKENDE_V4_DB` ya da
`veri/cikti/v4/perakende.duckdb`); devralınacak markdown önbelleği yoksa onu isteyen testler atlanır."""

import pytest

from yasam_egrisi import ortam


@pytest.fixture
def markdown_onbellegi():
    """Markdown'ın `cikti/` dizini; yoksa test atlanır (önbellek temizlenmiş olabilir)."""
    kok = ortam.markdown_ciktisi()
    if not (kok / "kosular").is_dir():
        pytest.skip(f"markdown önbelleği yok ({kok}): önce markdown ızgarasını koşun")
    return kok
