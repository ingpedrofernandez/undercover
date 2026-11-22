import { useState } from "react";
import type { RecipeVersion } from "../api";
import { time } from "../format";
import { DiffView } from "./DiffView";

export function RecipeVersions({
  recipes,
}: Readonly<{ recipes: RecipeVersion[] }>) {
  const [chosen, setChosen] = useState<number>();
  const selected =
    recipes.find((recipe) => recipe.version === chosen) ?? recipes.at(0);

  return (
    <>
      <div className="table-scroll">
        <table className="table">
          <thead>
            <tr>
              <th>Recipe</th>
              <th>Approved by</th>
              <th>Approved</th>
              <th>Reason</th>
            </tr>
          </thead>
          <tbody>
            {recipes.map((recipe) => (
              <tr
                key={recipe.version}
                aria-current={recipe === selected ? "true" : undefined}
                className={recipe === selected ? "selected" : ""}
              >
                <td className="nowrap">
                  <button
                    type="button"
                    className="link-button mono"
                    onClick={() => {
                      setChosen(recipe.version);
                    }}
                  >
                    Recipe {recipe.version}
                  </button>
                </td>
                <td className="nowrap">{recipe.approved_by}</td>
                <td className="nowrap mono">{time(recipe.approved_at)}</td>
                <td className="small">{recipe.reason}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {selected && (
        <DiffView
          lines={selected.diff}
          label={`What recipe ${String(selected.version)} changed`}
        />
      )}
    </>
  );
}
