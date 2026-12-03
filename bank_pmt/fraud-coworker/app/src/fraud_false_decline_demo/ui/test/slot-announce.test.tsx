// The waiting slots say what they wait for to a screen reader (review finding 6): a live status with the label's words.
import { render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { InlineSlot, Slot } from "@/components/fraud/parts";

describe("the waiting slots announce their label", () => {
  it("a block slot carries its label in a live status", () => {
    render(<Slot height={96} label="Genie is answering" />);
    expect(screen.getByRole("status")).toHaveTextContent("Genie is answering");
  });

  it("an inline slot announces its label once it shows", async () => {
    render(<InlineSlot width={96} label="Checking the record" />);
    await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent("Checking the record"));
  });
});
