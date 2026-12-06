import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { Pagination } from "../components/ui/Pagination";

describe("Pagination", () => {
  it("shows the visible range and disables Previous on the first page", () => {
    render(<Pagination page={1} totalPages={3} count={45} pageSize={20} onPageChange={() => undefined} />);
    expect(screen.getByText("Showing 1–20 of 45")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /previous/i })).toBeDisabled();
  });
  it("requests the next page", () => {
    const onPageChange = vi.fn();
    render(<Pagination page={2} totalPages={3} count={45} pageSize={20} onPageChange={onPageChange} />);
    fireEvent.click(screen.getByRole("button", { name: /next/i }));
    expect(onPageChange).toHaveBeenCalledWith(3);
  });
  it("renders nothing for an empty list", () => {
    const { container } = render(<Pagination page={1} totalPages={1} count={0} pageSize={20} onPageChange={() => undefined} />);
    expect(container).toBeEmptyDOMElement();
  });
});
