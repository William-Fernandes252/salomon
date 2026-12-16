import { render, screen, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { describe, expect, it, vi } from "vitest";
import type { CitationAnchor } from "./api";
import { PdfCitationViewer } from "./PdfCitationViewer";

interface MockDocumentProps {
  children?: ReactNode;
  suspense?: boolean;
}

// PDF.js cannot run under happy-dom; the real <Document> is replaced by a probe that records props.
const documentProps = vi.hoisted(() => ({ latest: null as MockDocumentProps | null }));

vi.mock("react-pdf", () => ({
  Document: (props: MockDocumentProps) => {
    documentProps.latest = props;
    return <div data-testid="pdf-document">{props.children}</div>;
  },
  Page: () => <div data-testid="pdf-page" />,
}));
vi.mock("react-pdf/dist/pdf.worker.entry.js", () => ({}));
vi.mock("react-pdf/dist/Page/AnnotationLayer.css", () => ({}));
vi.mock("react-pdf/dist/Page/TextLayer.css", () => ({}));

function makeAnchor(precision: CitationAnchor["bbox_precision"]): CitationAnchor {
  return {
    document_sha256: "a".repeat(64),
    visibility: "workspace_private",
    file_name: "hglg11.pdf",
    page_number: 1,
    cited_text: "Receita de Locacao",
    bbox_coords: [0.1, 0.2, 0.6, 0.3],
    bbox_precision: precision,
  };
}

describe("PdfCitationViewer", () => {
  it("renders the PDF only after the worker is ready and disables suspense", async () => {
    render(<PdfCitationViewer pdfUrl="/doc.pdf" pageCount={3} activeAnchor={null} />);

    await waitFor(() => expect(screen.getByTestId("pdf-document")).toBeInTheDocument());
    expect(documentProps.latest?.suspense).toBe(false);
  });

  it("draws percentage-positioned overlays, dashed for page fallback and solid for exact blocks", async () => {
    const { container, rerender } = render(
      <PdfCitationViewer
        pdfUrl="/doc.pdf"
        pageCount={3}
        activeAnchor={makeAnchor("exact_block")}
      />,
    );
    await waitFor(() => expect(screen.getByTestId("pdf-document")).toBeInTheDocument());

    const exact = container.querySelector<HTMLElement>('[aria-hidden="true"]');
    expect(exact?.style.left).toBe("10%");
    expect(exact?.style.top).toBe("20%");
    expect(exact?.className).toContain("border-emerald-400");
    expect(exact?.className).not.toContain("border-dashed");

    rerender(
      <PdfCitationViewer
        pdfUrl="/doc.pdf"
        pageCount={3}
        activeAnchor={makeAnchor("page_fallback")}
      />,
    );
    const fallback = container.querySelector<HTMLElement>('[aria-hidden="true"]');
    expect(fallback?.className).toContain("border-dashed");
  });
});
