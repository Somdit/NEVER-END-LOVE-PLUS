// NEVER END LOVE PLUS
// Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
// The terms of use are in LICENSE.md.
// DO NOT REMOVE THIS COPYRIGHT NOTICE

#pragma once

#include <3ds.h>

namespace lpdlc {

enum BuiltinId : u32 {

    BI_VERSION      = 32000,
    BI_TAKE_REQUEST = 32001,
    BI_REQUEST_ARG  = 32002,
    BI_ADD_POINTS   = 32003,
    BI_GET_VALUE    = 32004,

    BI_TODAY_SHOW   = 32006,
    BI_TODAY_HIDE   = 32007,
    BI_TODAY_PLACE  = 32008,

    BI_TODAY_CAMERA = 32009,
    BI_BG_LAYER     = 32010,
    BI_REF_MARK     = 32011,
    BI_FIRST = BI_VERSION, BI_LAST = 32015,

    BI_COMM_TAKE   = 32020,
    BI_COMM_EXIT   = 32021,
    BI_COMM_POLL   = 32022,

    BI_COMM_DONE   = 32023,
    BI_COMM_RESULT = 32024,

    BI_COMM_TRACE  = 32025,
    BI_COMM_DATE   = 32026,

    BI_COMM_TODAY  = 32027,

    BI_COMM_FIRST = 32020, BI_COMM_LAST = 32029,

    BI_DT_PICK = 32030,
    BI_DT_TALK = 32031,
    BI_DT_DONE = 32032,
    BI_DT_FIRST = 32030, BI_DT_LAST = 32039,

    BI_ADDON_FIRST = 32040, BI_ADDON_LAST = 32049,
};

constexpr u32 COMM_CAMERA_CODE = 9000;

}
