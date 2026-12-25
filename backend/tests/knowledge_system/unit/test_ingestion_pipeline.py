"""
Tests for the ingestion processing pipeline.
"""

from unittest.mock import Mock

from app.knowledge_system.ingestion.pipeline import ProcessingPipeline
from app.knowledge_system.ingestion.models import Chunk, ProcessingDocument


def test_pipeline_uses_default_components():
    """
    Pipeline should create default components when none are provided.
    """

    pipeline = ProcessingPipeline()

    assert pipeline.splitter is not None
    assert pipeline.normalizer is not None
    assert pipeline.deduplicator is not None


def test_pipeline_accepts_custom_components():
    """
    Pipeline should use injected dependencies.
    """

    splitter = Mock()
    normalizer = Mock()
    deduplicator = Mock()

    pipeline = ProcessingPipeline(
        splitter=splitter,
        normalizer=normalizer,
        deduplicator=deduplicator,
    )

    assert pipeline.splitter is splitter
    assert pipeline.normalizer is normalizer
    assert pipeline.deduplicator is deduplicator


def test_duplicate_document_returns_empty_list():
    """
    Duplicate documents should not be split.
    """

    document = ProcessingDocument(
        id="doc-1",
        content="Hello world",
    )

    normalized = ProcessingDocument(
        id="doc-1",
        content="hello world",
    )

    splitter = Mock()
    normalizer = Mock()
    deduplicator = Mock()

    normalizer.normalize.return_value = normalized
    deduplicator.is_duplicate.return_value = True

    pipeline = ProcessingPipeline(
        splitter=splitter,
        normalizer=normalizer,
        deduplicator=deduplicator,
    )

    result = pipeline.process(document)

    assert result == []

    normalizer.normalize.assert_called_once_with(document)
    deduplicator.is_duplicate.assert_called_once_with(normalized)

    splitter.split.assert_not_called()


def test_non_duplicate_document_is_split():
    """
    Non-duplicate documents should be split into chunks.
    """

    document = ProcessingDocument(
        id="doc-1",
        content="Hello world",
    )

    normalized = ProcessingDocument(
        id="doc-1",
        content="hello world",
    )

    chunks = [
        Chunk(
            id="chunk-1",
            document_id="doc-1",
            text="hello",
            index=0,
        ),
        Chunk(
            id="chunk-2",
            document_id="doc-1",
            text="world",
            index=1,
        ),
    ]

    splitter = Mock()
    normalizer = Mock()
    deduplicator = Mock()

    normalizer.normalize.return_value = normalized
    deduplicator.is_duplicate.return_value = False
    splitter.split.return_value = chunks

    pipeline = ProcessingPipeline(
        splitter=splitter,
        normalizer=normalizer,
        deduplicator=deduplicator,
    )

    result = pipeline.process(document)

    assert result == chunks

    normalizer.normalize.assert_called_once_with(document)
    deduplicator.is_duplicate.assert_called_once_with(normalized)
    splitter.split.assert_called_once_with(normalized)


def test_pipeline_returns_chunks_from_splitter():
    """
    Pipeline should return exactly what the splitter produces.
    """

    document = ProcessingDocument(
        id="doc-42",
        content="Some content",
    )

    chunk = Chunk(
        id="chunk-1",
        document_id="doc-42",
        text="Some content",
        index=0,
    )

    splitter = Mock()
    normalizer = Mock()
    deduplicator = Mock()

    normalizer.normalize.return_value = document
    deduplicator.is_duplicate.return_value = False
    splitter.split.return_value = [chunk]

    pipeline = ProcessingPipeline(
        splitter=splitter,
        normalizer=normalizer,
        deduplicator=deduplicator,
    )

    result = pipeline.process(document)

    assert len(result) == 1
    assert result[0] == chunk
def test_real_processing_document_pipeline_uses_content_alias():
    """
    Exercise the actual normalizer, deduplicator, and splitter.
    """

    from app.knowledge_system.ingestion.models import ProcessingDocument

    document = ProcessingDocument(
        id="integration-doc-1",
        content="  Hello   world  ",
        source="integration-test",
        metadata={"company": "Example Corp"},
    )

    pipeline = ProcessingPipeline()

    chunks = pipeline.process(document)

    assert document.content == "Hello world"
    assert document.text == "Hello world"

    assert len(chunks) == 1
    assert chunks[0].text == "Hello world"
    assert chunks[0].document_id == "integration-doc-1"
    assert chunks[0].metadata["company"] == "Example Corp"


def test_processing_document_text_property_updates_content():
    from app.knowledge_system.ingestion.models import ProcessingDocument

    document = ProcessingDocument(
        id="alias-doc-1",
        content="original",
    )

    document.text = "updated"

    assert document.content == "updated"
    assert document.text == "updated"


def test_real_pipeline_deduplicates_repeated_content():
    from app.knowledge_system.ingestion.models import ProcessingDocument

    pipeline = ProcessingPipeline()

    first = ProcessingDocument(
        id="duplicate-doc-1",
        content="Repeated research content",
    )

    second = ProcessingDocument(
        id="duplicate-doc-2",
        content="Repeated research content",
    )

    first_result = pipeline.process(first)
    second_result = pipeline.process(second)

    assert len(first_result) == 1
    assert second_result == []


def test_splitter_rejects_invalid_chunk_configuration():
    import pytest

    invalid_configs = [
        {"chunk_size": 0, "chunk_overlap": 0},
        {"chunk_size": -1, "chunk_overlap": 0},
        {"chunk_size": 10, "chunk_overlap": 10},
        {"chunk_size": 10, "chunk_overlap": 11},
        {"chunk_size": True, "chunk_overlap": 0},
        {"chunk_size": 10, "chunk_overlap": True},
        {"chunk_size": 10, "chunk_overlap": -1},
    ]

    for config in invalid_configs:
        with pytest.raises(ValueError):
            from app.knowledge_system.ingestion.splitter import TextSplitter
            TextSplitter(**config)


def test_splitter_preserves_chunk_offsets_and_parent_document():
    from app.knowledge_system.ingestion.models import ProcessingDocument
    from app.knowledge_system.ingestion.splitter import TextSplitter

    document = ProcessingDocument(
        id="offset-doc-1",
        content="abcdefghij",
        metadata={"source": "test"},
    )

    splitter = TextSplitter(
        chunk_size=6,
        chunk_overlap=2,
    )

    chunks = splitter.split(document)

    assert [chunk.text for chunk in chunks] == [
        "abcdef",
        "efghij",
    ]

    assert [chunk.start_char for chunk in chunks] == [0, 4]
    assert [chunk.end_char for chunk in chunks] == [6, 10]

    assert all(
        chunk.document_id == "offset-doc-1"
        for chunk in chunks
    )

    assert all(
        chunk.metadata["source"] == "test"
        for chunk in chunks
    )
