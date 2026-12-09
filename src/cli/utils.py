from models import ScanConfig


def _split_values(values: list[str]) -> list[str]:
    result = []
    for value in values:
        result.extend(value.split())
    return result


def build_config(**fields: list[str] | int | None) -> ScanConfig:
    """ScanConfig из CLI-значений. Списки дополнительно режутся по пробелам:
    `--exclude-dir ".git venv"` — то же, что два флага."""
    return ScanConfig(
        **{
            key: _split_values(value) if isinstance(value, list) else value
            for key, value in fields.items()
            if value is not None and value != []
        }
    )
