from pathlib import Path

from langchain_core.exceptions import OutputParserException
from langchain_core.prompts import ChatPromptTemplate
from pydantic import BaseModel, ConfigDict, Field

from quizgecko.core.llm import get_structured_model
from quizgecko.multimodal.document import (
    PDFEngine,
    extract_pdf_text,
    read_pdf_with_model,
)


class InvoiceLine(BaseModel):
    """One row of the invoice table."""

    # Strict JSON schemas require that no extra fields are allowed.
    model_config = ConfigDict(extra="forbid")

    description: str = Field(description="What was bought")
    price: float = Field(description="Price before discount, as a number")
    discount: float = Field(description="Discount on this row, 0 if none")
    amount: float = Field(description="What this row comes to after discount")


class Invoice(BaseModel):
    """An invoice as typed fields instead of loose text."""

    model_config = ConfigDict(extra="forbid")

    vendor: str | None = Field(
        description="Who issued the invoice, often only in the logo. Null if absent."
    )
    invoice_id: str = Field(description="The invoice number, without a leading '#'")
    order_id: str | None = Field(description="The order reference, null if absent")
    payment_id: str | None = Field(description="The payment reference, null if absent")
    transaction_type: str | None = Field(
        description="Such as 'purchase', null if absent"
    )
    paid_at: str | None = Field(
        description="When it was paid, as printed on the invoice"
    )
    currency: str = Field(description="The currency code, such as INR or USD")
    lines: list[InvoiceLine] = Field(description="Every row of the invoice table")
    sub_total: float = Field(description="The sub total before discount and tax")
    total_discount: float = Field(description="The total discount")
    tax: float = Field(description="The tax charged")
    grand_total: float = Field(description="The final amount due")

    @property
    def totals_add_up(self) -> bool:
        """True when sub_total - total_discount + tax equals grand_total.

        Rounded to 2 decimals, so small floating point error does not fail it.
        """
        expected = self.sub_total - self.total_discount + self.tax
        return round(expected, 2) == round(self.grand_total, 2)

    def __str__(self) -> str:
        """What print(invoice) shows: a header, the table, then the totals."""
        headers = ("No.", "Description", "Price", "Discount", "Amount")
        rows = [
            (
                str(number),
                line.description,
                f"{line.price:.2f}",
                f"{line.discount:.2f}",
                f"{line.amount:.2f}",
            )
            for number, line in enumerate(self.lines, start=1)
        ]

        # Each column is as wide as its widest cell, so the table lines up.
        widths = [max(len(row[i]) for row in (headers, *rows)) for i in range(5)]

        def render(cells: tuple[str, ...]) -> str:
            # Numbers read better right-aligned, text left-aligned.
            left = f"{cells[0]:<{widths[0]}}  {cells[1]:<{widths[1]}}"
            right = "  ".join(f"{c:>{w}}" for c, w in zip(cells[2:], widths[2:]))
            return f"  {left}  {right}"

        divider = "  " + "-" * (sum(widths) + 8)
        totals = (
            ("Sub total", self.sub_total),
            ("Discount", self.total_discount),
            ("Tax", self.tax),
            ("Grand total", self.grand_total),
        )
        label_width = max(len(label) for label, _ in totals)

        return "\n".join(
            [
                f"{self.vendor or 'Unknown vendor'} — invoice {self.invoice_id}",
                f"Paid at: {self.paid_at}",
                "",
                render(headers),
                divider,
                *(render(row) for row in rows),
                "",
                *(
                    f"  {label:<{label_width}}  {value:>10.2f} {self.currency}"
                    for label, value in totals
                ),
            ]
        )


INVOICE_PROMPT = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            "Read the invoice and fill in the fields. The seller's name often appears "
            "only as a logo at the top: treat that as the vendor. Copy the amounts exactly as "
            "printed, as plain numbers without the currency code. Put the currency "
            "code in its own field. Use null for anything the invoice does not show, "
            "and never invent a value.",
        ),
        ("human", "{text}"),
    ]
)


READ_INVOICE_PROMPT = (
    "Write out this invoice exactly as printed. Include any name shown only in the "
    "logo, and keep the line items as a Markdown table."
)


def read_invoice(path: str | Path, engine: PDFEngine | None = "native") -> Invoice:
    """Read an invoice PDF into typed fields.

    A model reads the page by default, because pypdf sees only the text layer:
    it drops logos, so the seller's name goes missing, and it flattens the table
    so the columns run together. `engine` is passed to read_pdf_with_model().

    Pass engine=None for the free pypdf path, which costs nothing but cannot see
    a logo. Use it only when you do not need the vendor.
    """
    path = Path(path)
    text = (
        extract_pdf_text(path).text
        if engine is None
        else read_pdf_with_model(path, prompt=READ_INVOICE_PROMPT, engine=engine)
    )

    if not text.strip():
        raise ValueError(f"No text found in {path.name}.")

    chain = INVOICE_PROMPT | get_structured_model(Invoice)
    try:
        return chain.invoke({"text": text})
    except OutputParserException as error:
        raise RuntimeError(
            f"The model's answer did not match the schema: {error}"
        ) from error
