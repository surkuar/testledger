"""Source paths derived from report names, before checking which files git tracks."""


def pytest_file(classname: str) -> str | None:
    """pytest's xunit2 reports drop the ``file`` attribute. Its classname is the dotted module path plus the class, e.g. ``tests.test_a.TestB``."""
    parts = classname.split(".")
    while parts and parts[-1][:1].isupper():  # pytest class names start with a capital letter
        parts.pop()
    return "/".join(parts) + ".py" if parts else None


def java_files(classname: str) -> tuple[str, ...]:
    """Surefire uses '$' between an outer class and its nested classes."""
    parts = classname.partition("$")[0].split(".")
    if len(parts) < 2 or not all(part.isidentifier() for part in parts):
        return ()
    return ("/".join(parts) + ".java",)
