import { handleWriteError } from './session.svelte.js';
import { fmt, t } from './i18n/index.js';

/** Tracks one save action: in progress, last result and the message announced to screen readers. */
export class SaveState {
	saving = $state(false);
	kind = $state<'idle' | 'saved' | 'error'>('idle');
	message = $state('');
	#timer: ReturnType<typeof setTimeout> | undefined;

	async run(action: () => Promise<void>, successMessage: string = t.common.saved): Promise<boolean> {
		if (this.saving) return false;
		clearTimeout(this.#timer);
		this.saving = true;
		this.kind = 'idle';
		this.message = t.common.saving;
		try {
			await action();
			this.kind = 'saved';
			this.message = successMessage;
			this.#timer = setTimeout(() => {
				if (this.kind === 'saved') {
					this.kind = 'idle';
					this.message = '';
				}
			}, 6000);
			return true;
		} catch (err) {
			this.fail(fmt(t.common.errorPrefix, { message: handleWriteError(err) }));
			return false;
		} finally {
			this.saving = false;
		}
	}

	fail(message: string): void {
		clearTimeout(this.#timer);
		this.kind = 'error';
		this.message = message;
	}

	reset(): void {
		clearTimeout(this.#timer);
		this.kind = 'idle';
		this.message = '';
	}
}
