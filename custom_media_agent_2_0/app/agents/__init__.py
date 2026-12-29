from app.agents import runtime

CreativeManagerRuntime = runtime.CreativeManagerRuntime


def __getattr__(name: str):
    if name == "AGENTS_SDK_AVAILABLE":
        return runtime.AGENTS_SDK_AVAILABLE
    raise AttributeError(name)


__all__ = ["AGENTS_SDK_AVAILABLE", "CreativeManagerRuntime"]
