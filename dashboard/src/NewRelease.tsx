import { useEffect, useState } from "react";
import { FaTimes } from "react-icons/fa";
import { version } from "../../package.json";

const REPO = "adv-inn/Deckify";
const DISMISSED = "dismissed-release";

const isNewer = (tag: string) => tag.localeCompare(`v${version}`, "en", { numeric: true }) > 0;

/** Says that a newer Deckify is out, until it is installed or the message is closed. */
export default function NewRelease() {
  const [tag, setTag] = useState<string | null>(null);

  useEffect(() => {
    fetch(`https://api.github.com/repos/${REPO}/releases/latest`)
      .then((response) => response.json())
      .then(({ tag_name }) => isNewer(tag_name) && tag_name !== localStorage.getItem(DISMISSED) && setTag(tag_name))
      .catch(() => {}); // Offline, or over GitHub's hourly limit: there is nothing to say
  }, []);

  if (!tag) return null;

  const dismiss = () => {
    localStorage.setItem(DISMISSED, tag);
    setTag(null);
  };

  return (
    <div className="mb-4 flex items-center gap-4 rounded bg-slab pl-4">
      <p className="flex-1 py-3">Deckify {tag.slice(1)} is out. Run the installer again to update.</p>
      <a href={`https://github.com/${REPO}/releases/latest`} className="press shrink-0 py-3 font-semibold text-accent">
        What's new
      </a>
      <button onClick={dismiss} aria-label="Close" className="press grid size-12 shrink-0 place-items-center">
        <FaTimes />
      </button>
    </div>
  );
}
