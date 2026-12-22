// Genie writes dish ids in brackets ("Masala Dosa [D2101]") so the server can show cards for them.
// The ids are hidden from the text, including a half-written one while the reply is still streaming.
export function displayText(content) {
  return (content ?? "")
    .replace(/ ?\[D\d{4}\]/g, "")
    .replace(/ ?\[D?\d{0,4}$/, "");
}
