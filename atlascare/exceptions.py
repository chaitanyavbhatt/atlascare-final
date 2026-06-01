"""Custom-exceptions for AtlasCare tools"""

class ToolError(Exception):
    code = "TOOL_ERROR"


class OrderNotFoundError(ToolError):
    code = "ORDER_NOT_FOUND"


class LineItemNotFoundError(ToolError):
    code = "LINE_ITEM_NOT_FOUND"


class CustomerNotFoundError(ToolError):
    code = "CUSTOMER_NOT_FOUND"


class AddressNotFoundError(ToolError):
    code = "ADDRESS_NOT_FOUND"


class InvalidAddressError(ToolError):
    code = "INVALID_ADDRESS"


class OperationNotAllowedError(ToolError):
    code = "OPERATION_NOT_ALLOWED"


class RefundLimitExceededError(ToolError):
    code = "REFUND_LIMIT_EXCEEDED"


class UnsupportedRefundMethodError(ToolError):
    code = "UNSUPPORTED_REFUND_METHOD"


class PaymentGatewayTimeoutError(ToolError):
    code = "PAYMENT_GATEWAY_TIMEOUT"
