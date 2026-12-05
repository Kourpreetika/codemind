import type { TreeNode } from "../types/repository";

interface FolderTreeProps {
  nodes: TreeNode[];
  selectedPath: string | null;
  onSelectFile: (path: string) => void;
}

export function FolderTree({ nodes, selectedPath, onSelectFile }: FolderTreeProps) {
  return (
    <ul className="space-y-0.5">
      {nodes.map((node) => (
        <TreeItem key={node.path} node={node} selectedPath={selectedPath} onSelectFile={onSelectFile} />
      ))}
    </ul>
  );
}

function TreeItem({
  node,
  selectedPath,
  onSelectFile,
}: {
  node: TreeNode;
  selectedPath: string | null;
  onSelectFile: (path: string) => void;
}) {
  if (node.type === "directory") {
    return (
      <li>
        <details open>
          <summary className="cursor-pointer list-none px-2 py-1.5 text-sm text-mute hover:bg-panel hover:text-ivory">
            {node.name}
          </summary>
          <div className="ml-3 border-l border-line pl-2">
            <FolderTree nodes={node.children ?? []} selectedPath={selectedPath} onSelectFile={onSelectFile} />
          </div>
        </details>
      </li>
    );
  }

  const selected = node.path === selectedPath;
  return (
    <li>
      <button
        type="button"
        onClick={() => {
          onSelectFile(node.path);
        }}
        className={
          selected
            ? "w-full border-l-2 border-copper bg-panel px-2 py-1.5 text-left font-mono text-xs text-ivory"
            : "w-full border-l-2 border-transparent px-2 py-1.5 text-left font-mono text-xs text-mute hover:bg-panel hover:text-ivory"
        }
        aria-current={selected ? "true" : undefined}
      >
        {node.name}
      </button>
    </li>
  );
}
