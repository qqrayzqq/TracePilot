from enum import StrEnum


class ToolStatus(StrEnum):
    SUCCESS = "success"
    PARTIAL_DATA = "partial_data"
    ERROR = "error"
    NO_DATA = "no_data"
