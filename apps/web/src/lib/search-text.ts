export interface TextPart {
  text: string;
  match: boolean;
}

/** Lowercase without Vietnamese accents, the way Catalog compares names ("Đ" -> "d"). */
export function foldVietnamese(value: string): string {
  return Array.from(value.normalize("NFC"), foldChar).join("");
}

function foldChar(char: string): string {
  const lower = char.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase();
  return lower === "đ" ? "d" : lower; // i18n-ignore: accent folding
}

/**
 * Split `text` into parts, marking where the words of `query` appear, ignoring case and
 * accents: "ban phim" marks "Bàn" and "phím" in "Bàn phím cơ".
 */
export function highlightMatches(text: string, query: string): TextPart[] {
  const chars = Array.from(text.normalize("NFC"));
  // Folded text plus, for each folded character, the original character it came from.
  let folded = "";
  const origin: number[] = [];
  chars.forEach((char, index) => {
    const part = foldChar(char);
    folded += part;
    for (let i = 0; i < part.length; i += 1) origin.push(index);
  });

  const marked = new Array<boolean>(chars.length).fill(false);
  for (const word of new Set(foldVietnamese(query).split(/\s+/).filter(Boolean))) {
    for (let at = folded.indexOf(word); at !== -1; at = folded.indexOf(word, at + 1)) {
      for (let i = at; i < at + word.length; i += 1) marked[origin[i]] = true;
    }
  }

  const parts: TextPart[] = [];
  chars.forEach((char, index) => {
    const last = parts[parts.length - 1];
    if (last && last.match === marked[index]) last.text += char;
    else parts.push({ text: char, match: marked[index] });
  });
  return parts;
}
