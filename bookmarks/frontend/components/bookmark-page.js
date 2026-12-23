import { HeadlessElement } from "../utils/element.js";
import { FocusTrapController, isKeyboardActive } from "../utils/focus.js";

class BookmarkPage extends HeadlessElement {
  init() {
    this.update = this.update.bind(this);
    this.onToggleNotes = this.onToggleNotes.bind(this);
    this.onToggleBulkEdit = this.onToggleBulkEdit.bind(this);
    this.onBulkActionChange = this.onBulkActionChange.bind(this);
    this.onToggleAll = this.onToggleAll.bind(this);
    this.onToggleBookmark = this.onToggleBookmark.bind(this);
    this.onExecuteClick = this.onExecuteClick.bind(this);
    this.onConfirmSubmit = this.onConfirmSubmit.bind(this);
    this.onTurboSubmitEnd = this.onTurboSubmitEnd.bind(this);
    this.onBulkFormSubmit = this.onBulkFormSubmit.bind(this);
    this.onWindowKeyDown = this.onWindowKeyDown.bind(this);
    this.closeReplaceModal = this.closeReplaceModal.bind(this);

    this.replaceModalOpen = false;
    this.focusTrap = null;

    this.oldItems = [];
    this.update();
    document.addEventListener("bookmark-list-updated", this.update);
    document.addEventListener("confirm:submit", this.onConfirmSubmit);
    document.addEventListener("turbo:submit-end", this.onTurboSubmitEnd);
  }

  disconnectedCallback() {
    document.removeEventListener("bookmark-list-updated", this.update);
    document.removeEventListener("confirm:submit", this.onConfirmSubmit);
    document.removeEventListener("turbo:submit-end", this.onTurboSubmitEnd);
    window.removeEventListener("keydown", this.onWindowKeyDown);
    this.replaceModal?.querySelectorAll("[data-close-modal]").forEach((el) => {
      el.removeEventListener("click", this.closeReplaceModal);
    });
    if (this.replaceModalOpen) {
      document.body.classList.remove("scroll-lock");
    }
    this.focusTrap?.destroy();
  }

  update() {
    const items = this.querySelectorAll("ul.bookmark-list > li");
    this.updateTooltips(items);
    this.updateNotesToggles(items, this.oldItems);
    this.updateBulkEdit(items, this.oldItems);
    this.oldItems = items;
  }

  updateTooltips(items) {
    // Add tooltip to title if it is truncated
    items.forEach((item) => {
      const titleAnchor = item.querySelector(".title > a");
      const titleSpan = titleAnchor.querySelector("span");
      if (titleSpan.offsetWidth > titleAnchor.offsetWidth) {
        titleAnchor.dataset.tooltip = titleSpan.textContent;
      } else {
        delete titleAnchor.dataset.tooltip;
      }
    });
  }

  updateNotesToggles(items, oldItems) {
    oldItems.forEach((oldItem) => {
      const oldToggle = oldItem.querySelector(".toggle-notes");
      if (oldToggle) {
        oldToggle.removeEventListener("click", this.onToggleNotes);
      }
    });

    items.forEach((item) => {
      const notesToggle = item.querySelector(".toggle-notes");
      if (notesToggle) {
        notesToggle.addEventListener("click", this.onToggleNotes);
      }
    });
  }

  onToggleNotes(event) {
    event.preventDefault();
    event.stopPropagation();
    event.target.closest("li").classList.toggle("show-notes");
  }

  updateBulkEdit() {
    if (this.hasAttribute("no-bulk-edit")) {
      return;
    }

    // Remove existing listeners
    this.activeToggle?.removeEventListener("click", this.onToggleBulkEdit);
    this.actionSelect?.removeEventListener("change", this.onBulkActionChange);
    this.allCheckbox?.removeEventListener("change", this.onToggleAll);
    this.executeButton?.removeEventListener("click", this.onExecuteClick);
    this.bulkForm?.removeEventListener("submit", this.onBulkFormSubmit);
    this.replaceModal?.querySelectorAll("[data-close-modal]").forEach((el) => {
      el.removeEventListener("click", this.closeReplaceModal);
    });
    this.bookmarkCheckboxes?.forEach((checkbox) => {
      checkbox.removeEventListener("change", this.onToggleBookmark);
    });

    // Re-query elements
    this.activeToggle = this.querySelector(".bulk-edit-active-toggle");
    this.actionSelect = this.querySelector("select[name='bulk_action']");
    this.allCheckbox = this.querySelector(".bulk-edit-checkbox.all input");
    this.bookmarkCheckboxes = Array.from(
      this.querySelectorAll(".bulk-edit-checkbox:not(.all) input"),
    );
    this.selectAcross = this.querySelector("label.select-across");
    this.executeButton = this.querySelector("button[name='bulk_execute']");
    this.bulkForm = this.querySelector("form.bookmark-actions");
    this.replaceModal = this.querySelector("ld-bulk-replace-modal");
    this.replaceConfirmButton = this.querySelector(
      "button[name='bulk_replace_confirm']",
    );
    this.replaceOldTag = this.querySelector("input[name='bulk_old_tag_name']");
    this.replaceNewTag = this.querySelector("input[name='bulk_new_tag_name']");
    this.replaceModal?.querySelectorAll("[data-close-modal]").forEach((el) => {
      el.addEventListener("click", this.closeReplaceModal);
    });

    // Add listeners
    this.activeToggle.addEventListener("click", this.onToggleBulkEdit);
    this.actionSelect.addEventListener("change", this.onBulkActionChange);
    this.allCheckbox.addEventListener("change", this.onToggleAll);
    this.executeButton.addEventListener("click", this.onExecuteClick);
    this.bulkForm?.addEventListener("submit", this.onBulkFormSubmit);
    this.bookmarkCheckboxes.forEach((checkbox) => {
      checkbox.addEventListener("change", this.onToggleBookmark);
    });

    // Keep selection while Replace tag modal remains open for error correction;
    // reset checkboxes once the modal closes after a completed replacement.
    if (!this.replaceModalOpen) {
      this.allCheckbox.checked = false;
      this.bookmarkCheckboxes.forEach((checkbox) => {
        checkbox.checked = false;
      });
      this.updateSelectAcross(false);
    } else if (this.replaceSelectedIds?.length > 0) {
      const selectedSet = new Set(this.replaceSelectedIds);
      this.bookmarkCheckboxes.forEach((checkbox) => {
        checkbox.checked = selectedSet.has(checkbox.value);
      });
      this.allCheckbox.checked =
        this.bookmarkCheckboxes.length > 0 &&
        this.bookmarkCheckboxes.every((checkbox) => checkbox.checked);
      this.updateSelectAcross(Boolean(this.replaceSelectAcross));
    }
    this.updateExecuteButton();

    // Update total number of bookmarks
    const totalHolder = this.querySelector("[data-bookmarks-total]");
    const total = totalHolder?.dataset.bookmarksTotal || 0;
    const totalSpan = this.selectAcross.querySelector("span.total");
    totalSpan.textContent = total;
  }

  onToggleBulkEdit() {
    const isActive = this.classList.toggle("active");
    if (!isActive) {
      this.closeReplaceModal(false);
    }
  }

  onBulkActionChange() {
    const prevAction = this.dataset.bulkAction;
    this.dataset.bulkAction = this.actionSelect.value;
    if (this.actionSelect.value !== "bulk_replace") {
      this.closeReplaceModal(false);
      if (prevAction === "bulk_replace" && this.allCheckbox) {
        this.allCheckbox.checked = false;
        this.bookmarkCheckboxes.forEach((checkbox) => {
          checkbox.checked = false;
        });
        this.updateSelectAcross(false);
        this.updateExecuteButton();
      }
    }
  }

  onExecuteClick(event) {
    const button = event.currentTarget;
    if (this.actionSelect?.value !== "bulk_replace") {
      delete button.dataset.confirmAction;
      delete button.dataset.confirmQuestion;
      return;
    }

    button.dataset.confirmAction = "open_replace_modal";
    button.dataset.confirmQuestion = "Replace tag on selected bookmarks?";
    // Close any stale feedback toast when starting a fresh replace confirmation
    const toast = this.querySelector("#bulk-replace-toast");
    if (toast) {
      toast.className = "";
      toast.replaceChildren();
    }
    event.preventDefault();
  }

  onConfirmSubmit(event) {
    if (
      this.actionSelect?.value === "bulk_replace" &&
      event.detail?.button === this.executeButton
    ) {
      this.openReplaceModal();
    }
  }

  onTurboSubmitEnd(event) {
    if (
      !event.target.classList?.contains("bookmark-actions") ||
      this.actionSelect?.value !== "bulk_replace"
    ) {
      return;
    }
    setTimeout(() => {
      const toast = this.querySelector("#bulk-replace-toast .toast");
      if (toast && toast.classList.contains("toast-success")) {
        this.closeReplaceModal(true);
      } else if (toast && toast.classList.contains("toast-error")) {
        const oldErr = this.querySelector("#bulk-replace-error-old");
        if (oldErr && oldErr.textContent.trim() && this.replaceOldTag) {
          this.replaceOldTag.classList.add("is-error");
          this.replaceOldTag.setAttribute("aria-invalid", "true");
          this.replaceOldTag.focus({ focusVisible: isKeyboardActive() });
        } else if (this.replaceNewTag) {
          if (oldErr) {
            this.replaceOldTag?.classList.remove("is-error");
            this.replaceOldTag?.removeAttribute("aria-invalid");
          }
          this.replaceNewTag.classList.add("is-error");
          this.replaceNewTag.setAttribute("aria-invalid", "true");
          this.replaceNewTag.focus({ focusVisible: isKeyboardActive() });
        }
      }
    }, 0);
  }

  openReplaceModal() {
    if (!this.replaceModal) {
      return;
    }
    const anyChecked = this.bookmarkCheckboxes.some((checkbox) => {
      return checkbox.checked;
    });
    if (!anyChecked) {
      return;
    }
    // Defer opening until after ld-confirm-dropdown finishes closing and restoring focus
    requestAnimationFrame(() => {
      this.replaceModal.hidden = false;
      this.replaceModal.classList.add("active");
      this.replaceModalOpen = true;
      document.body.classList.add("scroll-lock");
      window.addEventListener("keydown", this.onWindowKeyDown);
      this.focusTrap?.destroy();
      const container = this.replaceModal.querySelector(".modal-container");
      if (container) {
        container.setAttribute("aria-modal", "true");
        this.focusTrap = new FocusTrapController(container);
      }
      if (this.replaceOldTag) {
        this.replaceOldTag.focus({ focusVisible: isKeyboardActive() });
      }
    });
  }

  closeReplaceModal(eventOrRestore = null, preventDefault = true) {
    let restoreFocus = true;
    if (typeof eventOrRestore === "boolean") {
      restoreFocus = eventOrRestore;
    } else if (
      preventDefault &&
      eventOrRestore &&
      typeof eventOrRestore.preventDefault === "function"
    ) {
      eventOrRestore.preventDefault();
    }
    if (!this.replaceModal || !this.replaceModalOpen) {
      return;
    }
    this.replaceModal.classList.remove("active");
    this.replaceModal.hidden = true;
    this.replaceModal
      .querySelector(".modal-container")
      ?.removeAttribute("aria-modal");
    this.replaceModalOpen = false;
    document.body.classList.remove("scroll-lock");
    window.removeEventListener("keydown", this.onWindowKeyDown);
    this.focusTrap?.destroy();
    this.focusTrap = null;
    if (restoreFocus && this.executeButton) {
      this.executeButton.focus({ focusVisible: isKeyboardActive() });
    }
    const toast = this.querySelector("#bulk-replace-toast");
    if (toast && this.replaceModal) {
      this.replaceModal.prepend(toast);
    }
  }

  onWindowKeyDown(event) {
    if (event.key === "Escape" && this.replaceModalOpen) {
      if (document.querySelector("ld-confirm-dropdown")) {
        return;
      }
      event.preventDefault();
      this.closeReplaceModal(true);
    }
  }

  onBulkFormSubmit() {
    if (this.actionSelect?.value === "bulk_replace") {
      this.replaceSelectedIds = this.bookmarkCheckboxes
        .filter((checkbox) => checkbox.checked)
        .map((checkbox) => checkbox.value);
      this.replaceSelectAcross = Boolean(
        this.selectAcross?.querySelector("input")?.checked,
      );
      if (this.replaceOldTag) {
        this.replaceOldTag.classList.remove("is-error");
        this.replaceOldTag.removeAttribute("aria-invalid");
      }
      if (this.replaceNewTag) {
        this.replaceNewTag.classList.remove("is-error");
        this.replaceNewTag.removeAttribute("aria-invalid");
      }
      const existingToast = this.querySelector("#bulk-replace-toast");
      if (existingToast) {
        existingToast.replaceChildren();
      }
      const oldErr = this.querySelector("#bulk-replace-error-old");
      if (oldErr) oldErr.replaceChildren();
      const newErr = this.querySelector("#bulk-replace-error-new");
      if (newErr) newErr.replaceChildren();
    }
  }

  onToggleAll() {
    const allChecked = this.allCheckbox.checked;
    this.bookmarkCheckboxes.forEach((checkbox) => {
      checkbox.checked = allChecked;
    });
    this.updateSelectAcross(allChecked);
    this.updateExecuteButton();
  }

  onToggleBookmark() {
    const allChecked = this.bookmarkCheckboxes.every((checkbox) => {
      return checkbox.checked;
    });
    this.allCheckbox.checked = allChecked;
    this.updateSelectAcross(allChecked);
    this.updateExecuteButton();
  }

  updateSelectAcross(allChecked) {
    if (allChecked) {
      this.selectAcross.classList.remove("d-none");
    } else {
      this.selectAcross.classList.add("d-none");
      this.selectAcross.querySelector("input").checked = false;
    }
  }

  updateExecuteButton() {
    const anyChecked = this.bookmarkCheckboxes.some((checkbox) => {
      return checkbox.checked;
    });
    this.executeButton.disabled = !anyChecked;
    if (this.replaceConfirmButton) {
      this.replaceConfirmButton.disabled = !anyChecked;
    }
  }
}

customElements.define("ld-bookmark-page", BookmarkPage);
