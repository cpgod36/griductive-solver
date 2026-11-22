/**
 * Translates structured clue JSON from `PublicState.to_dict()` into concise,
 * natural-language clue statements for display on revealed cards.
 */
(function (global) {
  "use strict";

  function labelForCell(cell, charMap) {
    const info = charMap.get(cell);
    return info ? `${info.name} (${cell})` : cell;
  }

  function renderRegion(region, charMap) {
    if (!region || typeof region !== "object") {
      return "unknown region";
    }
    switch (region.type) {
      case "ROW":
        return `row ${region.row}`;
      case "COLUMN":
        return `column ${region.column}`;
      case "NEIGHBORS":
        return `neighbors of ${labelForCell(region.of, charMap)}`;
      case "CELLS": {
        const cells = region.cells || [];
        return `${cells.length === 1 ? "cell" : "cells"} ${cells.join(", ")}`;
      }
      default:
        return String(region.type || "region");
    }
  }

  /** "Row 1 has" but "Cells A1, B2 have" / "Neighbors of X have". */
  function regionSubject(region, charMap) {
    const text = renderRegion(region, charMap);
    const plural = region && (region.type === "CELLS" || region.type === "NEIGHBORS")
      && !(region.type === "CELLS" && (region.cells || []).length === 1);
    return `${text[0].toUpperCase()}${text.slice(1)} ${plural ? "have" : "has"}`;
  }

  function renderClue(clue, charMap) {
    if (!clue || typeof clue !== "object") {
      return "";
    }
    switch (clue.type) {
      case "FACT": {
        const who = labelForCell(clue.cell, charMap);
        const role = clue.status === "CRIMINAL" ? "a Criminal" : "Innocent";
        return `${who} is ${role}.`;
      }
      case "SAME":
        return `${labelForCell(clue.a, charMap)} and ${labelForCell(clue.b, charMap)} share the same status.`;
      case "DIFFERENT":
        return `${labelForCell(clue.a, charMap)} and ${labelForCell(clue.b, charMap)} have different statuses.`;
      case "EXACTLY": {
        const regionText = renderRegion(clue.region, charMap);
        if (clue.k === 0) {
          return `No criminals in ${regionText}.`;
        }
        const noun = clue.k === 1 ? "criminal" : "criminals";
        return `Exactly ${clue.k} ${noun} in ${regionText}.`;
      }
      case "AT_LEAST": {
        const regionText = renderRegion(clue.region, charMap);
        const noun = clue.k === 1 ? "criminal" : "criminals";
        return `At least ${clue.k} ${noun} in ${regionText}.`;
      }
      case "AT_MOST": {
        const regionText = renderRegion(clue.region, charMap);
        if (clue.k === 0) {
          return `No criminals in ${regionText}.`;
        }
        const noun = clue.k === 1 ? "criminal" : "criminals";
        return `At most ${clue.k} ${noun} in ${regionText}.`;
      }
      case "PARITY": {
        const parityWord = clue.parity === "ODD" ? "an odd" : "an even";
        return `${regionSubject(clue.region, charMap)} ${parityWord} number of criminals.`;
      }
      case "COMPARE": {
        const right = renderRegion(clue.right, charMap);
        const relMap = {
          MORE: "more criminals than",
          FEWER: "fewer criminals than",
          EQUAL: "the same number of criminals as",
        };
        const phrase = relMap[clue.relation] || String(clue.relation);
        return `${regionSubject(clue.left, charMap)} ${phrase} ${right}.`;
      }
      default:
        return JSON.stringify(clue);
    }
  }

  global.GriductiveClues = {
    renderClue,
    renderRegion,
    labelForCell,
  };
})(window);
