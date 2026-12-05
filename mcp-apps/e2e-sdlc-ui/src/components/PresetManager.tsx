import type { LauncherPreset } from "../types";

export interface PresetManagerProps {
  presets: LauncherPreset[];
  selectedPresetId: string;
  presetNameDraft: string;
  busy?: boolean;
  error?: { error_code: string | null; error_message: string } | null;
  onSelectPreset: (presetId: string) => void;
  onNameDraftChange: (name: string) => void;
  onSavePreset: (name: string, presetId: string | null) => Promise<void> | void;
  onDeletePreset: (presetId: string) => Promise<void> | void;
  onClearError?: () => void;
}

export function PresetManager({
  presets,
  selectedPresetId,
  presetNameDraft,
  busy = false,
  error = null,
  onSelectPreset,
  onNameDraftChange,
  onSavePreset,
  onDeletePreset,
  onClearError,
}: PresetManagerProps) {
  return (
    <section className="card" aria-label="Saved presets">
      <div className="row-between">
        <h3 className="card-title">Saved Presets ({presets.length}/25)</h3>
        {selectedPresetId ? (
          <button
            type="button"
            className="btn btn-sm"
            onClick={() => onSelectPreset("")}
            disabled={busy}
          >
            + New Preset
          </button>
        ) : null}
      </div>

      {error ? (
        <div className="banner banner-danger" role="alert">
          <div className="row-between">
            <span className="mono" style={{ fontWeight: 600 }}>
              {error.error_code ?? "preset_error"}
            </span>
            {onClearError ? (
              <button
                type="button"
                className="btn btn-sm"
                onClick={onClearError}
              >
                Dismiss
              </button>
            ) : null}
          </div>
          <span>{error.error_message}</span>
        </div>
      ) : null}

      <div className="row">
        <select
          aria-label="Preset selector"
          className="select select-inline"
          value={selectedPresetId}
          disabled={busy}
          onChange={(ev) => onSelectPreset(ev.target.value)}
        >
          <option value="">
            {presets.length === 0
              ? "-- No saved presets (0/25) --"
              : "-- Choose a preset --"}
          </option>
          {presets.map((preset) => (
            <option key={preset.id} value={preset.id}>
              {preset.name}
            </option>
          ))}
        </select>
        <button
          type="button"
          className="btn btn-sm btn-danger"
          aria-label="Delete preset"
          disabled={!selectedPresetId || busy}
          onClick={() => {
            if (selectedPresetId) {
              void onDeletePreset(selectedPresetId);
            }
          }}
        >
          Delete
        </button>
      </div>

      <div className="row">
        <input
          type="text"
          aria-label="Preset name"
          className="input"
          style={{ flex: "1 1 160px", width: "auto" }}
          maxLength={60}
          placeholder="Preset name..."
          value={presetNameDraft}
          disabled={busy}
          onChange={(ev) => onNameDraftChange(ev.target.value)}
        />
        <button
          type="button"
          className="btn"
          disabled={busy}
          onClick={() =>
            void onSavePreset(presetNameDraft, selectedPresetId || null)
          }
        >
          Save Preset
        </button>
      </div>
    </section>
  );
}
