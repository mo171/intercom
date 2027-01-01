"""Recording in Phoenix: every step, prompt and passage, on YOUR OWN computer.

Off unless PHOENIX_URL is set (docker-compose.phoenix.yml sets it). Two things keep a visitor's
words from being recorded by accident:

    the setting     only accepts an address on this computer (app/config.py)
    the libraries   are not in the normal image, so a deployed service can't record at all
"""

from contextlib import AbstractContextManager

from app.config import Settings


class Recorder:
    """Records every LangGraph run, from the moment it is made until stop()."""

    def __init__(self, url: str, key: str, project: str):
        try:  # optional packages: here, so the service runs without them
            from openinference.instrumentation.langchain import LangChainInstrumentor
            from phoenix.otel import register
        except ImportError as error:
            raise RuntimeError(
                "PHOENIX_URL is set, but the recording libraries are not installed: "
                "uv sync --group phoenix, or docker-compose.phoenix.yml") from error
        self.provider = register(
            endpoint=f"{url.rstrip('/')}/v1/traces", api_key=key,
            project_name=project,
            protocol="http/protobuf", batch=True, set_global_tracer_provider=False, verbose=False)
        self.instrumentor = LangChainInstrumentor()
        self.instrumentor.instrument(tracer_provider=self.provider)

    def paused(self) -> AbstractContextManager:
        from openinference.instrumentation import suppress_tracing

        return suppress_tracing()

    def stop(self) -> None:
        self.instrumentor.uninstrument()
        self.provider.shutdown()  # sends what is still waiting


def start_recording(settings: Settings, project: str) -> Recorder | None:
    if not settings.phoenix_url:
        return None
    return Recorder(settings.phoenix_url, settings.phoenix_api_key.get_secret_value(), project)
