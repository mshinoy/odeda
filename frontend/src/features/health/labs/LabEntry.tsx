import { Upload } from "lucide-react";
import { useRef, useState, type FormEvent, type ReactNode } from "react";
import {
  useAddLabReport,
  useImportLabs,
  useSaveLabResult,
  type LabResultWrite,
  type LabTest,
} from "@/api/queries/useLabs";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { dayFromFilename } from "@/features/health/labs/labText";

function FilePick({
  label,
  accept,
  onPick,
}: {
  label: string;
  accept: string;
  onPick: (file: File) => void;
}) {
  const input = useRef<HTMLInputElement>(null);
  return (
    <>
      <input
        ref={input}
        type="file"
        accept={accept}
        className="sr-only"
        tabIndex={-1}
        aria-label={label}
        onChange={(event) => {
          const file = event.target.files?.[0];
          event.target.value = "";
          if (file) onPick(file);
        }}
      />
      <Button type="button" variant="outline" size="sm" onClick={() => input.current?.click()}>
        <Upload />
        {label}
      </Button>
    </>
  );
}

function Field({ id, label, children }: { id: string; label: string; children: ReactNode }) {
  return (
    <div className="flex flex-col gap-1">
      <Label htmlFor={id}>{label}</Label>
      {children}
    </div>
  );
}

const BLANK: LabResultWrite = {
  date: "",
  test: "",
  value: "",
  unit: "",
  reference: "",
  source: "",
};

/** One result typed in. Naming a test already on record fills in its unit and range. */
function ResultForm({ tests }: { tests: LabTest[] }) {
  const save = useSaveLabResult();
  const [form, setForm] = useState(BLANK);
  const set = (patch: Partial<LabResultWrite>) => setForm((prev) => ({ ...prev, ...patch }));

  const name = (test: string) => {
    const known = tests.find((t) => t.test.toLowerCase() === test.trim().toLowerCase());
    set({ test, ...(known && { unit: known.latest.unit, reference: known.latest.reference }) });
  };

  const submit = (event: FormEvent) => {
    event.preventDefault();
    // The date and the unit stay: a report is usually several tests in a row.
    save.mutate(form, { onSuccess: () => set({ test: "", value: "", reference: "" }) });
  };

  const input = (key: keyof LabResultWrite, props: Record<string, unknown> = {}) => (
    <Input
      id={`lab-${key}`}
      value={form[key] ?? ""}
      onChange={(e) => set({ [key]: e.target.value })}
      {...props}
    />
  );

  return (
    <form onSubmit={submit} className="grid items-end gap-3 sm:grid-cols-3 lg:grid-cols-6">
      <Field id="lab-date" label="Date">
        {input("date", { type: "date", required: true })}
      </Field>
      <Field id="lab-test" label="Test">
        {input("test", {
          required: true,
          list: "lab-test-names",
          onChange: (e: { target: { value: string } }) => name(e.target.value),
        })}
        <datalist id="lab-test-names">
          {tests.map((t) => (
            <option key={t.test} value={t.test} />
          ))}
        </datalist>
      </Field>
      <Field id="lab-value" label="Value">
        {input("value", { required: true })}
      </Field>
      <Field id="lab-unit" label="Unit">
        {input("unit")}
      </Field>
      <Field id="lab-reference" label="Lab range">
        {input("reference", { placeholder: "70-100 or <200" })}
      </Field>
      <Button type="submit" disabled={save.isPending}>
        Save result
      </Button>
      {save.error && <p className="text-destructive col-span-full text-sm">{save.error.message}</p>}
    </form>
  );
}

/** A report file and the date it belongs to, read from the file's name when it starts with one. */
function ReportForm() {
  const add = useAddLabReport();
  const [file, setFile] = useState<File | null>(null);
  const [day, setDay] = useState("");

  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (file) add.mutate({ day, file }, { onSuccess: () => setFile(null) });
  };

  return (
    <form onSubmit={submit} className="flex flex-wrap items-end gap-3 text-sm">
      <FilePick
        label="Choose a report"
        accept="application/pdf,image/png,image/jpeg,image/webp,image/heic"
        onPick={(picked) => {
          setFile(picked);
          setDay(dayFromFilename(picked.name) ?? day);
        }}
      />
      {file && (
        <>
          <span className="break-all">{file.name}</span>
          <Field id="lab-report-day" label="Date of the results">
            <Input
              id="lab-report-day"
              type="date"
              required
              value={day}
              onChange={(e) => setDay(e.target.value)}
            />
          </Field>
          <Button type="submit" size="sm" disabled={add.isPending}>
            Attach
          </Button>
        </>
      )}
      {add.error && <span className="text-destructive">{add.error.message}</span>}
    </form>
  );
}

/** The ways results get in. Nothing is read out of a report: it is only kept. */
export function LabEntry({ tests }: { tests: LabTest[] }) {
  const importCsv = useImportLabs();
  const [adding, setAdding] = useState(false);
  const done = importCsv.data;

  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center gap-2">
        <FilePick label="Upload CSV" accept=".csv,text/csv" onPick={(f) => importCsv.mutate(f)} />
        <Button
          type="button"
          variant="outline"
          size="sm"
          aria-expanded={adding}
          onClick={() => setAdding(!adding)}
        >
          Add a result
        </Button>
        <ReportForm />
      </div>
      <p className="text-muted-foreground text-xs">
        CSV columns: date, test, value, unit, reference, source. Reports (PDF or picture) are kept
        with their date; nothing is read out of them.
      </p>
      <p role="status" className="text-sm empty:hidden">
        {done &&
          `Added ${String(done.added)}, updated ${String(done.updated)}, ${String(done.unchanged)} already there.`}
      </p>
      {importCsv.error && <p className="text-destructive text-sm">{importCsv.error.message}</p>}
      {adding && <ResultForm tests={tests} />}
    </div>
  );
}
