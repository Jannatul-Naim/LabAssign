"""Smart Lab Equipment Kit Allocator - Tkinter interface. Run: python app.py"""
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

import pandas as pd

import allocator as core

DATA = Path(__file__).resolve().parent / "data"


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Smart Lab Equipment Kit Allocator")
        self.geometry("1120x700")
        self.minsize(900, 600)
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure("Treeview", rowheight=25)
        style.configure("Treeview.Heading", font=("TkDefaultFont", 10, "bold"))

        self.result = None
        self.flexible = tk.BooleanVar(value=False)
        self.status = tk.StringVar()

        bar = ttk.Frame(self, padding=8)
        bar.pack(fill="x")
        ttk.Button(bar, text="Full dataset",
                   command=lambda: self.load_set("groups.csv", "kits.csv")).pack(side="left")
        ttk.Button(bar, text="Demo: 5 groups, 3 kits",
                   command=lambda: self.load_set("demo_groups.csv", "demo_kits.csv")
                   ).pack(side="left", padx=6)
        ttk.Button(bar, text="Allocate kits", command=self.run).pack(side="right")
        ttk.Checkbutton(bar, text="Allow moving to another time slot",
                        variable=self.flexible, command=self.clear_result
                        ).pack(side="right", padx=12)

        # Packed before the tabs so it always keeps its space.
        ttk.Label(self, textvariable=self.status, padding=8).pack(side="bottom", fill="x")
        self.tabs = ttk.Notebook(self)
        self.tabs.pack(fill="both", expand=True, padx=8)
        self.build_groups_tab()
        self.build_kits_tab()
        self.build_result_tab()

        self.load_set("groups.csv", "kits.csv")

    # ------------------------------------------------------------ widgets
    def make_table(self, parent, columns, widths, height=10):
        frame = ttk.Frame(parent)
        table = ttk.Treeview(frame, columns=columns, show="headings", height=height)
        for col, width in zip(columns, widths):
            table.heading(col, text=col.replace("_", " ").title())
            table.column(col, width=width, minwidth=50)
        scroll = ttk.Scrollbar(frame, command=table.yview)
        table.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        table.pack(side="left", fill="both", expand=True)
        return frame, table

    @staticmethod
    def fill(table, rows, columns):
        table.delete(*table.get_children())
        for row in rows:
            table.insert("", "end", values=[row.get(c, "") for c in columns])

    def build_groups_tab(self):
        tab = ttk.Frame(self.tabs, padding=8)
        self.tabs.add(tab, text="Groups & experiments")

        form = ttk.LabelFrame(tab, text="Group details (separate tools with ; )", padding=8)
        form.pack(side="bottom", fill="x", pady=(8, 0))
        self.form = {}
        places = [("group_id", 0, 0), ("experiment", 0, 2), ("time_slot", 0, 4),
                  ("available_kit", 1, 0), ("required_tools", 1, 2)]
        for name, row, col in places:
            ttk.Label(form, text=name.replace("_", " ").title()
                      ).grid(row=row, column=col, sticky="w", padx=4, pady=3)
            if name == "time_slot":
                box = ttk.Combobox(form, width=16)
            else:
                box = ttk.Entry(form, width=14)
            box.grid(row=row, column=col + 1, sticky="ew", padx=4,
                     columnspan=3 if name == "required_tools" else 1)
            self.form[name] = box
        form.columnconfigure(3, weight=1)

        buttons = ttk.Frame(form)
        buttons.grid(row=2, column=0, columnspan=6, sticky="w", pady=(6, 0))
        for text, command in [("Add / update", self.save_group), ("Delete", self.delete_group),
                              ("Clear form", self.clear_form),
                              ("Open CSV", lambda: self.open_csv("groups")),
                              ("Save CSV", lambda: self.save_csv(self.groups))]:
            ttk.Button(buttons, text=text, command=command).pack(side="left", padx=3)

        frame, self.group_table = self.make_table(
            tab, core.GROUP_COLUMNS, [70, 220, 470, 110, 90])
        frame.pack(fill="both", expand=True)
        self.group_table.bind("<<TreeviewSelect>>", self.show_group)

    def build_kits_tab(self):
        tab = ttk.Frame(self.tabs, padding=8)
        self.tabs.add(tab, text="Equipment kits")
        buttons = ttk.Frame(tab)
        buttons.pack(side="bottom", fill="x", pady=(8, 0))
        for text, command in [("Toggle available / maintenance", self.toggle_kit),
                              ("Open CSV", lambda: self.open_csv("kits")),
                              ("Save CSV", lambda: self.save_csv(self.kits))]:
            ttk.Button(buttons, text=text, command=command).pack(side="left", padx=3)
        frame, self.kit_table = self.make_table(tab, core.KIT_COLUMNS, [60, 140, 680, 100])
        frame.pack(fill="both", expand=True)
        self.kit_table.tag_configure("off", foreground="#b3261e")

    def build_result_tab(self):
        tab = ttk.Frame(self.tabs, padding=8)
        self.tabs.add(tab, text="Result")
        self.ok_columns = ["group_id", "experiment", "kit_id", "time_slot", "note"]
        self.bad_columns = ["group_id", "experiment", "time_slot", "unavailable_tools", "reason"]

        ttk.Button(tab, text="Save result CSV", command=self.save_result
                   ).pack(side="bottom", anchor="w", pady=(8, 0))
        ttk.Label(tab, text="Allocated groups", foreground="#1b6e3c").pack(anchor="w")
        frame, self.ok_table = self.make_table(tab, self.ok_columns, [80, 380, 90, 110, 200], 11)
        frame.pack(fill="both", expand=True)
        ttk.Label(tab, text="Not allocated / unavailable equipment", foreground="#b3261e"
                  ).pack(anchor="w", pady=(8, 0))
        frame, self.bad_table = self.make_table(tab, self.bad_columns, [70, 210, 80, 180, 480], 6)
        frame.pack(fill="both", expand=True)

    # ------------------------------------------------------------ data
    def load_set(self, groups_file, kits_file):
        try:
            groups = core.load_groups(DATA / groups_file)
            kits = core.load_kits(DATA / kits_file)
        except (OSError, ValueError) as error:
            messagebox.showerror("Cannot load data", str(error))
            return
        self.groups, self.kits = groups, kits
        self.clear_form()
        self.refresh()

    def refresh(self):
        self.fill(self.group_table, self.groups.to_dict("records"), core.GROUP_COLUMNS)
        self.fill(self.kit_table, self.kits.to_dict("records"), core.KIT_COLUMNS)
        for item in self.kit_table.get_children():
            if self.kit_table.set(item, "status").lower() != "available":
                self.kit_table.item(item, tags=("off",))
        self.form["time_slot"]["values"] = sorted(self.groups["time_slot"].unique())
        self.clear_result()

    def clear_result(self):
        """Old results no longer match once the data or options change."""
        self.result = None
        self.fill(self.ok_table, [], self.ok_columns)
        self.fill(self.bad_table, [], self.bad_columns)
        working = (self.kits["status"].str.lower() == "available").sum()
        self.status.set(f"{len(self.groups)} groups, {working} of {len(self.kits)} kits "
                        "working. Press 'Allocate kits'.")

    def open_csv(self, kind):
        path = filedialog.askopenfilename(filetypes=[("CSV files", "*.csv")])
        if not path:
            return
        try:
            if kind == "groups":
                self.groups = core.load_groups(path)
            else:
                self.kits = core.load_kits(path)
        except (OSError, ValueError) as error:
            messagebox.showerror("Cannot load CSV", str(error))
            return
        self.refresh()

    def save_csv(self, frame):
        path = filedialog.asksaveasfilename(defaultextension=".csv",
                                            filetypes=[("CSV files", "*.csv")])
        if path:
            try:
                frame.to_csv(path, index=False)
            except OSError as error:
                messagebox.showerror("Cannot save CSV", str(error))

    def save_result(self):
        if self.result is None:
            messagebox.showinfo("No result", "Press 'Allocate kits' first.")
            return
        self.save_csv(core.result_to_frame(self.result))

    # ------------------------------------------------------------ groups
    def clear_form(self):
        for box in self.form.values():
            box.delete(0, "end")
        self.form["available_kit"].insert(0, "ANY")

    def show_group(self, _event=None):
        selected = self.group_table.selection()
        if selected:
            for name, box in self.form.items():
                box.delete(0, "end")
                box.insert(0, self.group_table.set(selected[0], name))

    def save_group(self):
        row = {name: box.get().strip() for name, box in self.form.items()}
        row["available_kit"] = row["available_kit"] or "ANY"
        empty = [name for name in core.GROUP_COLUMNS if not row[name]]
        if empty or not core.split_list(row["required_tools"]):
            messagebox.showwarning("Incomplete", "Fill in: " + ", ".join(empty or ["required_tools"]))
            return
        known = {k.upper() for k in self.kits["kit_id"]} | {"ANY"}
        unknown = [k for k in core.split_list(row["available_kit"]) if k.upper() not in known]
        if unknown:
            messagebox.showwarning("Unknown kit", "No such kit: " + ", ".join(unknown))
            return
        values = [row[c] for c in core.GROUP_COLUMNS]
        match = self.groups.index[self.groups["group_id"] == row["group_id"]]
        if len(match):
            self.groups.loc[match[0]] = values
        else:
            new = pd.DataFrame([values], columns=core.GROUP_COLUMNS)
            self.groups = pd.concat([self.groups, new], ignore_index=True)
        self.refresh()

    def delete_group(self):
        gid = self.form["group_id"].get().strip()
        if gid not in set(self.groups["group_id"]):
            messagebox.showinfo("Delete", "Select a group first.")
            return
        self.groups = self.groups[self.groups["group_id"] != gid].reset_index(drop=True)
        self.clear_form()
        self.refresh()

    def toggle_kit(self):
        selected = self.kit_table.selection()
        if not selected:
            messagebox.showinfo("Kit status", "Select a kit first.")
            return
        mask = self.kits["kit_id"] == self.kit_table.set(selected[0], "kit_id")
        now = self.kits.loc[mask, "status"].iloc[0].lower()
        self.kits.loc[mask, "status"] = "maintenance" if now == "available" else "available"
        self.refresh()

    # ------------------------------------------------------------ run
    def run(self):
        r = self.result = core.allocate(self.groups, self.kits, self.flexible.get())
        self.fill(self.ok_table, r.allocated, self.ok_columns)
        self.fill(self.bad_table, r.unallocated, self.bad_columns)
        text = (f"Allocated {len(r.allocated)} of {len(self.groups)} groups.   "
                f"Search nodes: {r.nodes}   Backtracks: {r.backtracks}")
        if r.limit_hit:
            text += "   (Search limit reached: a better allocation may exist.)"
        self.status.set(text)
        self.tabs.select(2)


if __name__ == "__main__":
    App().mainloop()
