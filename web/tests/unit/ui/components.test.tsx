import { fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it, vi } from "vitest";
import {
  Badge,
  CheckboxGroup,
  ConfirmDialog,
  Dialog,
  Formula,
  Page,
  Panel,
  ProgressFraction,
  Table,
  Tabs,
  TextField,
  Tree,
  TreeRow,
  WeightBar,
} from "../../../src/ui";

describe("Dialog", () => {
  it("opens as a dialog with its title and closes on cancel (Escape), close and backdrop", () => {
    const onClose = vi.fn();
    render(
      <Dialog open title="Rename plan" onClose={onClose}>
        <p>Body</p>
      </Dialog>,
    );
    const dialog = screen.getByRole("dialog", { name: "Rename plan" });
    fireEvent(dialog, new Event("cancel", { cancelable: true }));
    expect(onClose).toHaveBeenCalledTimes(1);
    fireEvent.click(within(dialog).getByRole("button", { name: "Close" }));
    expect(onClose).toHaveBeenCalledTimes(2);
    fireEvent.click(dialog);
    expect(onClose).toHaveBeenCalledTimes(3);
  });

  it("renders nothing inside while closed", () => {
    render(
      <Dialog open={false} title="Hidden" onClose={vi.fn()}>
        <p>Body</p>
      </Dialog>,
    );
    expect(screen.queryByText("Body")).toBeNull();
  });
});

describe("ConfirmDialog", () => {
  it("previews the change and calls the right handler", async () => {
    const user = userEvent.setup();
    const onConfirm = vi.fn();
    const onCancel = vi.fn();
    render(
      <ConfirmDialog
        open
        title="Unmark 3 topics?"
        confirmLabel="Unmark 3 topics"
        onConfirm={onConfirm}
        onCancel={onCancel}
      >
        <p>4.1 Simple interest</p>
      </ConfirmDialog>,
    );
    expect(screen.getByText("4.1 Simple interest")).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Cancel" }));
    expect(onCancel).toHaveBeenCalledTimes(1);
    await user.click(screen.getByRole("button", { name: "Unmark 3 topics" }));
    expect(onConfirm).toHaveBeenCalledTimes(1);
  });

  it("disables the confirm button while busy", () => {
    render(
      <ConfirmDialog
        open
        busy
        title="Unmark?"
        confirmLabel="Unmark"
        onConfirm={vi.fn()}
        onCancel={vi.fn()}
      >
        <p>x</p>
      </ConfirmDialog>,
    );
    const confirm = screen.getByRole("button", { name: "Unmark" });
    expect(confirm.hasAttribute("disabled")).toBe(true);
    expect(confirm.getAttribute("aria-busy")).toBe("true");
  });
});

describe("Tabs", () => {
  function Harness() {
    const [selected, setSelected] = useState("a");
    return (
      <Tabs
        label="Views"
        selected={selected}
        onSelect={setSelected}
        tabs={[
          { id: "a", label: "Alpha", panel: <p>Alpha panel</p> },
          { id: "b", label: "Beta", panel: <p>Beta panel</p> },
          { id: "c", label: "Gamma", panel: <p>Gamma panel</p> },
        ]}
      />
    );
  }

  it("moves with arrow keys, Home and End, wrapping at the ends", async () => {
    const user = userEvent.setup();
    render(<Harness />);
    const selected = () => screen.getByRole("tab", { selected: true }).textContent;
    screen.getByRole("tab", { name: "Alpha" }).focus();
    await user.keyboard("{ArrowRight}");
    expect(selected()).toBe("Beta");
    expect(document.activeElement).toBe(screen.getByRole("tab", { name: "Beta" }));
    await user.keyboard("{End}");
    expect(selected()).toBe("Gamma");
    await user.keyboard("{ArrowRight}");
    expect(selected()).toBe("Alpha");
    await user.keyboard("{ArrowLeft}");
    expect(selected()).toBe("Gamma");
    await user.keyboard("{Home}");
    expect(selected()).toBe("Alpha");
    expect(screen.getByRole("tabpanel").textContent).toBe("Alpha panel");
  });
});

describe("TreeRow", () => {
  it("labels its toggle, reflects aria-expanded and shows children only when expanded", async () => {
    const user = userEvent.setup();
    function Harness() {
      const [open, setOpen] = useState(false);
      return (
        <Tree label="Chapters">
          <TreeRow name="Chapter 4" expanded={open} onToggle={() => setOpen(!open)} margin="Pass 2">
            <TreeRow name="4.1 Simple interest" level={1} />
          </TreeRow>
        </Tree>
      );
    }
    render(<Harness />);
    const toggle = screen.getByRole("button", { name: "Expand Chapter 4" });
    expect(toggle.getAttribute("aria-expanded")).toBe("false");
    expect(screen.queryByText("4.1 Simple interest")).toBeNull();
    await user.click(toggle);
    const expanded = screen.getByRole("button", { name: "Collapse Chapter 4" });
    expect(expanded.getAttribute("aria-expanded")).toBe("true");
    expect(screen.getByText("4.1 Simple interest")).toBeTruthy();
    expect(screen.getByText("Pass 2").className).toContain("tree-margin");
  });

  it("has no toggle on a leaf row", () => {
    render(
      <Tree label="Chapters">
        <TreeRow name="Leaf" />
      </Tree>,
    );
    expect(screen.queryByRole("button")).toBeNull();
  });
});

describe("Page and Panel margin grid", () => {
  it("renders margin rows with margin cells and content", () => {
    const { container } = render(
      <Page title="Today" margin="9 Dec">
        <Panel title="Due" margin="3 items">
          <p>Body</p>
        </Panel>
      </Page>,
    );
    expect(container.querySelectorAll(".margin-row").length).toBe(2);
    expect(container.querySelectorAll(".margin-row > .margin-cell").length).toBe(2);
    expect(screen.getByRole("heading", { level: 1, name: "Today" })).toBeTruthy();
    expect(screen.getByRole("region", { name: "Due" })).toBeTruthy();
  });
});

describe("fields", () => {
  it("sets aria-invalid and describes the error and hint", () => {
    render(
      <TextField
        label="Hours"
        name="hours"
        value="0"
        onChange={vi.fn()}
        hint="Per week"
        error="Enter at least 1"
      />,
    );
    const input = screen.getByRole("textbox", { name: "Hours" });
    expect(input.getAttribute("aria-invalid")).toBe("true");
    expect(input).toHaveProperty("name", "hours");
    const described = input.getAttribute("aria-describedby") ?? "";
    const texts = described.split(" ").map((id) => document.getElementById(id)?.textContent);
    expect(texts).toEqual(["Per week", "Enter at least 1"]);
  });

  it("is valid without an error", () => {
    render(<TextField label="Hours" name="hours" value="3" onChange={vi.fn()} />);
    const input = screen.getByRole("textbox", { name: "Hours" });
    expect(input.getAttribute("aria-invalid")).toBeNull();
    expect(input.getAttribute("aria-describedby")).toBeNull();
  });

  it("CheckboxGroup reports values in option order", async () => {
    const user = userEvent.setup();
    const onChange = vi.fn();
    render(
      <CheckboxGroup
        label="Days"
        name="days"
        values={["wed"]}
        onChange={onChange}
        options={[
          { value: "mon", label: "Mon" },
          { value: "wed", label: "Wed" },
          { value: "fri", label: "Fri" },
        ]}
      />,
    );
    await user.click(screen.getByRole("checkbox", { name: "Fri" }));
    expect(onChange).toHaveBeenLastCalledWith(["wed", "fri"]);
    await user.click(screen.getByRole("checkbox", { name: "Mon" }));
    expect(onChange).toHaveBeenLastCalledWith(["mon", "wed"]);
    await user.click(screen.getByRole("checkbox", { name: "Wed" }));
    expect(onChange).toHaveBeenLastCalledWith([]);
  });
});

describe("ProgressFraction", () => {
  it("names the fraction and double-rules only a complete one", () => {
    const { rerender } = render(<ProgressFraction done={7} total={12} unit="topics" />);
    let el = screen.getByRole("img", { name: "7 of 12 topics" });
    expect(el.textContent).toBe("7/12");
    expect(el.className).not.toContain("fraction-complete");
    rerender(<ProgressFraction done={13} total={13} unit="topics" />);
    el = screen.getByRole("img", { name: "13 of 13 topics" });
    expect(el.className).toContain("fraction-complete");
    rerender(<ProgressFraction done={0} total={0} />);
    el = screen.getByRole("img", { name: "0 of 0 done" });
    expect(el.className).not.toContain("fraction-complete");
  });
});

describe("Badge", () => {
  it("uses plain words", () => {
    render(
      <>
        <Badge kind="outdated" />
        <Badge kind="auto" />
        <Badge kind="pass" pass={1} />
        <Badge kind="pass" pass={4} />
      </>,
    );
    for (const text of ["may be outdated", "auto", "First read", "Revision 3"]) {
      expect(screen.getByText(text)).toBeTruthy();
    }
  });
});

describe("Table", () => {
  const columns = [
    { key: "name", header: "Name" },
    { key: "marks", header: "Marks", align: "end" },
  ] as const;

  it("renders rows under named headers", () => {
    render(
      <Table
        caption="Questions"
        columns={columns}
        rows={[{ key: 1, cells: { name: "Simple interest", marks: "5" } }]}
      />,
    );
    expect(screen.getByRole("table", { name: "Questions" })).toBeTruthy();
    expect(screen.getByRole("columnheader", { name: "Marks" })).toBeTruthy();
    expect(screen.getByRole("cell", { name: "Simple interest" })).toBeTruthy();
  });

  it("shows the empty content instead of the body", () => {
    render(<Table caption="Questions" columns={columns} rows={[]} empty={<p>None yet</p>} />);
    expect(screen.getByText("None yet")).toBeTruthy();
    expect(screen.getAllByRole("row")).toHaveLength(2);
  });
});

describe("WeightBar", () => {
  it("scales the fill to the bar's full width and caps it", () => {
    const fill = (share: number, scaleMax: number) => {
      const { container, unmount } = render(
        <WeightBar label="Ch" share={share} scaleMax={scaleMax} />,
      );
      const width = (container.querySelector(".weight-fill") as HTMLElement).style.width;
      unmount();
      return width;
    };
    expect(fill(10, 20)).toBe("50%");
    expect(fill(30, 20)).toBe("100%");
    expect(fill(5, 0)).toBe("0%");
  });
});

describe("Formula", () => {
  const mathml = "<math><mi>x</mi><mo>=</mo><mn>2</mn></math>";

  it("renders the MathML it is given, block and inline", () => {
    const { container, rerender } = render(<Formula mathml={mathml} label="Solution" />);
    expect(container.querySelector("math")).not.toBeNull();
    expect(screen.getByRole("group", { name: "Solution" })).toBeTruthy();
    expect(container.firstElementChild?.tagName).toBe("DIV");
    rerender(<Formula mathml={mathml} display={false} />);
    expect(container.firstElementChild?.tagName).toBe("SPAN");
    expect(container.querySelector("math")).not.toBeNull();
  });
});
