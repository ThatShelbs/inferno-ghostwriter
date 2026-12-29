import { errorText } from '../../api/client'
import { useProjectMutations } from '../../api/hooks'
import type { ProjectOut } from '../../api/types.gen'
import { useToast } from '../../components/useToast'
import { isTypingTarget, useHotkey } from '../../lib/hotkeys'
import { changeName } from '../../lib/history'

/** Undo and redo for a post, with Ctrl/Cmd+Z, Ctrl/Cmd+Shift+Z and Ctrl+Y when `hotkeys` is on (text boxes keep their own). */
export function useUndoRedo(project: ProjectOut, { blocked, hotkeys = false }: { blocked: boolean; hotkeys?: boolean }) {
  const { undo, redo } = useProjectMutations(project.id)
  const toast = useToast()
  const pending = undo.isPending || redo.isPending
  const back = project.revisions[0]
  const forward = project.undone?.[0]
  const canUndo = !!back && !blocked && !pending
  const canRedo = !!forward && !blocked && !pending
  const run = (which: 'undo' | 'redo') => {
    const [mutation, step] = which === 'undo' ? [undo, back] : [redo, forward]
    if (!step || !(which === 'undo' ? canUndo : canRedo)) return
    mutation.mutate(undefined, {
      onSuccess: () => toast.success(`${which === 'undo' ? 'Undid' : 'Redid'} ${changeName(step)}.`),
      onError: (error) => toast.error(errorText(error)),
    })
  }
  const key = (which: 'undo' | 'redo') => (event: KeyboardEvent) => {
    if (isTypingTarget(event.target) || document.querySelector('dialog[open], [role="dialog"]')) return
    event.preventDefault()
    run(which)
  }
  useHotkey('mod+z', key('undo'), hotkeys)
  useHotkey('mod+shift+z', key('redo'), hotkeys)
  useHotkey('mod+y', key('redo'), hotkeys)
  return {
    undo: () => run('undo'),
    redo: () => run('redo'),
    undoing: undo.isPending,
    redoing: redo.isPending,
    canUndo,
    canRedo,
    undoName: back ? changeName(back) : '',
    redoName: forward ? changeName(forward) : '',
  }
}
