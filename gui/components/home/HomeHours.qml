import QtQuick
import "../charts"

// The hours of the week that were listened in, over the last 4 weeks.
HomeContent {
    HourGrid {
        objectName: "homeHours"
        width: parent.width
        title: "When you listen"
        values: homeVM.hours
        dayNames: statsVM.dayNames
        hourNames: statsVM.hourNames
        function canActivate(index) { return false }        // it is only read here
    }
}
