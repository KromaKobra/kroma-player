import QtQuick

// The one question about edits that are not saved, whatever is about to take their place.
// Editing asks it, and main.qml shows it in the window it is about.
ConfirmDialog {
    id: root

    // {name, save, discard}: whose edits they are, and what either answer does. It may also
    // have `keep`, for neither. `blocked` says whether they cannot be saved as they are.
    property var question: null
    readonly property string name: question?.name ?? ""

    signal saved()
    signal discarded()

    title: "Save changes to “" + name + "”?"
    body: "Your changes have not been saved."
    confirmText: "Save"
    otherText: "Discard"
    cancelText: "Keep editing"
    confirmable: !question?.blocked?.()
    takesKeys: true
    onConfirmed: saved()
    onOther: discarded()

    // It is closed by the time anything happens. The keyboard is back in the field then,
    // and another question can be asked.
    property var _answer: null
    onSaved: _answer = question.save
    onDiscarded: _answer = question.discard
    onClosed: {
        const answer = _answer ?? question?.keep
        _answer = null
        question = null
        answer?.()
    }
}
