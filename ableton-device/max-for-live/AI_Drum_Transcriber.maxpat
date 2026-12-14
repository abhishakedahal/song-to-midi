{
  "patcher": {
    "fileversion": 1,
    "appversion": {
      "major": 8,
      "minor": 6,
      "revision": 0,
      "architecture": "x64",
      "modernui": 1
    },
    "classnamespace": "box",
    "rect": [
      100.0,
      100.0,
      560.0,
      620.0
    ],
    "openinpresentation": 1,
    "default_fontsize": 11.0,
    "default_fontname": "Arial",
    "devicewidth": 332.0,
    "description": "AI Drum Transcriber \u2014 Audio to Editable MIDI for Ableton Live",
    "boxes": [
      {
        "box": {
          "id": "obj_title",
          "maxclass": "live.comment",
          "numinlets": 1,
          "numoutlets": 0,
          "patching_rect": [
            20,
            10,
            180,
            20
          ],
          "presentation": 1,
          "presentation_rect": [
            10,
            6,
            175,
            20
          ],
          "text": "AI DRUM TRANSCRIBER",
          "fontsize": 12.0,
          "fontface": 1,
          "textcolor": [
            1.0,
            0.46,
            0.3,
            1.0
          ]
        }
      },
      {
        "box": {
          "id": "obj_health_lbl",
          "maxclass": "live.comment",
          "numinlets": 1,
          "numoutlets": 0,
          "patching_rect": [
            210,
            10,
            140,
            18
          ],
          "presentation": 1,
          "presentation_rect": [
            190,
            7,
            130,
            18
          ],
          "text": "Engine: checking...",
          "fontsize": 10.0
        }
      },
      {
        "box": {
          "id": "obj_btn_file",
          "maxclass": "live.text",
          "numinlets": 1,
          "numoutlets": 2,
          "patching_rect": [
            20,
            45,
            95,
            22
          ],
          "outlettype": [
            "",
            ""
          ],
          "presentation": 1,
          "presentation_rect": [
            10,
            32,
            95,
            22
          ],
          "mode": 0,
          "text": "Select Audio",
          "texton": "Select Audio"
        }
      },
      {
        "box": {
          "id": "obj_opendialog",
          "maxclass": "opendialog",
          "numinlets": 1,
          "numoutlets": 2,
          "patching_rect": [
            20,
            75,
            110,
            22
          ],
          "outlettype": [
            "",
            "bang"
          ],
          "text": "opendialog sound"
        }
      },
      {
        "box": {
          "id": "obj_msg_setfile",
          "maxclass": "message",
          "numinlets": 2,
          "numoutlets": 1,
          "patching_rect": [
            20,
            105,
            80,
            22
          ],
          "outlettype": [
            ""
          ],
          "text": "set_file $1"
        }
      },
      {
        "box": {
          "id": "obj_file_lbl",
          "maxclass": "live.comment",
          "numinlets": 1,
          "numoutlets": 0,
          "patching_rect": [
            140,
            45,
            200,
            18
          ],
          "presentation": 1,
          "presentation_rect": [
            112,
            34,
            210,
            18
          ],
          "text": "No file selected",
          "fontsize": 10.0
        }
      },
      {
        "box": {
          "id": "obj_btn_analyze",
          "maxclass": "live.text",
          "numinlets": 1,
          "numoutlets": 2,
          "patching_rect": [
            20,
            140,
            95,
            26
          ],
          "outlettype": [
            "",
            ""
          ],
          "presentation": 1,
          "presentation_rect": [
            10,
            62,
            95,
            26
          ],
          "mode": 0,
          "text": "Analyse",
          "texton": "Analyse",
          "bgcolor": [
            1.0,
            0.46,
            0.3,
            1.0
          ],
          "textcolor": [
            0.1,
            0.1,
            0.1,
            1.0
          ]
        }
      },
      {
        "box": {
          "id": "obj_msg_analyze",
          "maxclass": "message",
          "numinlets": 2,
          "numoutlets": 1,
          "patching_rect": [
            20,
            175,
            60,
            22
          ],
          "outlettype": [
            ""
          ],
          "text": "analyze"
        }
      },
      {
        "box": {
          "id": "obj_progress",
          "maxclass": "live.slider",
          "numinlets": 1,
          "numoutlets": 2,
          "patching_rect": [
            130,
            140,
            160,
            20
          ],
          "outlettype": [
            "",
            "float"
          ],
          "presentation": 1,
          "presentation_rect": [
            112,
            62,
            208,
            18
          ],
          "orientation": 1,
          "parameter_enable": 0,
          "shownumber": 0,
          "showname": 0,
          "slidercolor": [
            1.0,
            0.46,
            0.3,
            1.0
          ]
        }
      },
      {
        "box": {
          "id": "obj_state_lbl",
          "maxclass": "live.comment",
          "numinlets": 1,
          "numoutlets": 0,
          "patching_rect": [
            130,
            168,
            220,
            18
          ],
          "presentation": 1,
          "presentation_rect": [
            112,
            82,
            210,
            18
          ],
          "text": "idle",
          "fontsize": 10.0
        }
      },
      {
        "box": {
          "id": "obj_bpm",
          "maxclass": "live.numbox",
          "numinlets": 1,
          "numoutlets": 2,
          "patching_rect": [
            20,
            215,
            60,
            18
          ],
          "outlettype": [
            "",
            "float"
          ],
          "presentation": 1,
          "presentation_rect": [
            10,
            108,
            58,
            18
          ],
          "parameter_enable": 1,
          "saved_attribute_attributes": {
            "valueof": {
              "parameter_longname": "BPM",
              "parameter_shortname": "BPM",
              "parameter_type": 0,
              "parameter_mmin": 40.0,
              "parameter_mmax": 240.0,
              "parameter_initial_enable": 1,
              "parameter_initial": [
                120.0
              ],
              "parameter_unitstyle": 9
            }
          }
        }
      },
      {
        "box": {
          "id": "obj_msg_bpm",
          "maxclass": "message",
          "numinlets": 2,
          "numoutlets": 1,
          "patching_rect": [
            20,
            240,
            72,
            22
          ],
          "outlettype": [
            ""
          ],
          "text": "set_bpm $1"
        }
      },
      {
        "box": {
          "id": "obj_ts_menu",
          "maxclass": "live.menu",
          "numinlets": 1,
          "numoutlets": 3,
          "patching_rect": [
            100,
            215,
            55,
            18
          ],
          "outlettype": [
            "",
            "",
            "float"
          ],
          "presentation": 1,
          "presentation_rect": [
            74,
            108,
            48,
            18
          ],
          "parameter_enable": 1,
          "saved_attribute_attributes": {
            "valueof": {
              "parameter_longname": "TimeSig",
              "parameter_shortname": "Meter",
              "parameter_type": 2,
              "parameter_enum": [
                "4/4",
                "3/4",
                "6/8"
              ]
            }
          }
        }
      },
      {
        "box": {
          "id": "obj_msg_ts",
          "maxclass": "message",
          "numinlets": 2,
          "numoutlets": 1,
          "patching_rect": [
            100,
            240,
            62,
            22
          ],
          "outlettype": [
            ""
          ],
          "text": "set_ts $1"
        }
      },
      {
        "box": {
          "id": "obj_sub_menu",
          "maxclass": "live.menu",
          "numinlets": 1,
          "numoutlets": 3,
          "patching_rect": [
            165,
            215,
            68,
            18
          ],
          "outlettype": [
            "",
            "",
            "float"
          ],
          "presentation": 1,
          "presentation_rect": [
            128,
            108,
            62,
            18
          ],
          "parameter_enable": 1,
          "saved_attribute_attributes": {
            "valueof": {
              "parameter_longname": "Subdivision",
              "parameter_shortname": "Grid",
              "parameter_type": 2,
              "parameter_enum": [
                "auto",
                "1/4",
                "1/8",
                "1/16",
                "1/32",
                "1/8T",
                "1/16T"
              ]
            }
          }
        }
      },
      {
        "box": {
          "id": "obj_msg_sub",
          "maxclass": "message",
          "numinlets": 2,
          "numoutlets": 1,
          "patching_rect": [
            165,
            240,
            82,
            22
          ],
          "outlettype": [
            ""
          ],
          "text": "set_subdiv $1"
        }
      },
      {
        "box": {
          "id": "obj_strength_menu",
          "maxclass": "live.menu",
          "numinlets": 1,
          "numoutlets": 3,
          "patching_rect": [
            255,
            215,
            68,
            18
          ],
          "outlettype": [
            "",
            "",
            "float"
          ],
          "presentation": 1,
          "presentation_rect": [
            196,
            108,
            58,
            18
          ],
          "parameter_enable": 1,
          "saved_attribute_attributes": {
            "valueof": {
              "parameter_longname": "Quantize",
              "parameter_shortname": "Quant",
              "parameter_type": 2,
              "parameter_enum": [
                "1.0",
                "0.75",
                "0.5",
                "0.0"
              ]
            }
          }
        }
      },
      {
        "box": {
          "id": "obj_msg_strength",
          "maxclass": "message",
          "numinlets": 2,
          "numoutlets": 1,
          "patching_rect": [
            255,
            240,
            92,
            22
          ],
          "outlettype": [
            ""
          ],
          "text": "set_strength $1"
        }
      },
      {
        "box": {
          "id": "obj_btn_requant",
          "maxclass": "live.text",
          "numinlets": 1,
          "numoutlets": 2,
          "patching_rect": [
            355,
            215,
            70,
            20
          ],
          "outlettype": [
            "",
            ""
          ],
          "presentation": 1,
          "presentation_rect": [
            260,
            108,
            60,
            18
          ],
          "mode": 0,
          "text": "Apply Grid",
          "texton": "Apply Grid"
        }
      },
      {
        "box": {
          "id": "obj_msg_requant",
          "maxclass": "message",
          "numinlets": 2,
          "numoutlets": 1,
          "patching_rect": [
            355,
            240,
            70,
            22
          ],
          "outlettype": [
            ""
          ],
          "text": "requantize"
        }
      },
      {
        "box": {
          "id": "obj_sep_menu",
          "maxclass": "live.menu",
          "numinlets": 1,
          "numoutlets": 3,
          "patching_rect": [
            20,
            280,
            80,
            18
          ],
          "outlettype": [
            "",
            "",
            "float"
          ],
          "presentation": 1,
          "presentation_rect": [
            10,
            134,
            72,
            18
          ],
          "parameter_enable": 1,
          "saved_attribute_attributes": {
            "valueof": {
              "parameter_longname": "Separation",
              "parameter_shortname": "Sep",
              "parameter_type": 2,
              "parameter_enum": [
                "demucs",
                "hpss",
                "none"
              ]
            }
          }
        }
      },
      {
        "box": {
          "id": "obj_msg_sep",
          "maxclass": "message",
          "numinlets": 2,
          "numoutlets": 1,
          "patching_rect": [
            20,
            305,
            70,
            22
          ],
          "outlettype": [
            ""
          ],
          "text": "set_sep $1"
        }
      },
      {
        "box": {
          "id": "obj_ghost_tog",
          "maxclass": "live.toggle",
          "numinlets": 1,
          "numoutlets": 1,
          "patching_rect": [
            110,
            280,
            18,
            18
          ],
          "outlettype": [
            ""
          ],
          "presentation": 1,
          "presentation_rect": [
            90,
            134,
            18,
            18
          ],
          "parameter_enable": 1,
          "saved_attribute_attributes": {
            "valueof": {
              "parameter_longname": "GhostNotes",
              "parameter_shortname": "Ghost",
              "parameter_type": 2,
              "parameter_enum": [
                "off",
                "on"
              ],
              "parameter_initial_enable": 1,
              "parameter_initial": [
                1.0
              ]
            }
          }
        }
      },
      {
        "box": {
          "id": "obj_msg_ghost",
          "maxclass": "message",
          "numinlets": 2,
          "numoutlets": 1,
          "patching_rect": [
            110,
            305,
            78,
            22
          ],
          "outlettype": [
            ""
          ],
          "text": "set_ghost $1"
        }
      },
      {
        "box": {
          "id": "obj_mode_tab",
          "maxclass": "live.tab",
          "numinlets": 1,
          "numoutlets": 3,
          "patching_rect": [
            200,
            280,
            145,
            18
          ],
          "outlettype": [
            "",
            "",
            "float"
          ],
          "presentation": 1,
          "presentation_rect": [
            116,
            134,
            204,
            18
          ],
          "num_lines_patching": 1,
          "num_lines_presentation": 1,
          "parameter_enable": 1,
          "saved_attribute_attributes": {
            "valueof": {
              "parameter_longname": "MidiMode",
              "parameter_shortname": "Mode",
              "parameter_type": 2,
              "parameter_enum": [
                "Single Track",
                "Separate Tracks"
              ]
            }
          }
        }
      },
      {
        "box": {
          "id": "obj_msg_mode",
          "maxclass": "message",
          "numinlets": 2,
          "numoutlets": 1,
          "patching_rect": [
            200,
            305,
            80,
            22
          ],
          "outlettype": [
            ""
          ],
          "text": "set_mode $1"
        }
      },
      {
        "box": {
          "id": "obj_btn_insert",
          "maxclass": "live.text",
          "numinlets": 1,
          "numoutlets": 2,
          "patching_rect": [
            20,
            345,
            105,
            24
          ],
          "outlettype": [
            "",
            ""
          ],
          "presentation": 1,
          "presentation_rect": [
            10,
            160,
            102,
            24
          ],
          "mode": 0,
          "text": "Insert MIDI Clip",
          "texton": "Insert MIDI Clip"
        }
      },
      {
        "box": {
          "id": "obj_msg_insert",
          "maxclass": "message",
          "numinlets": 2,
          "numoutlets": 1,
          "patching_rect": [
            20,
            375,
            75,
            22
          ],
          "outlettype": [
            ""
          ],
          "text": "insert_live"
        }
      },
      {
        "box": {
          "id": "obj_btn_export",
          "maxclass": "live.text",
          "numinlets": 1,
          "numoutlets": 2,
          "patching_rect": [
            135,
            345,
            95,
            24
          ],
          "outlettype": [
            "",
            ""
          ],
          "presentation": 1,
          "presentation_rect": [
            118,
            160,
            96,
            24
          ],
          "mode": 0,
          "text": "Export .mid",
          "texton": "Export .mid"
        }
      },
      {
        "box": {
          "id": "obj_savedialog",
          "maxclass": "savedialog",
          "numinlets": 1,
          "numoutlets": 2,
          "patching_rect": [
            135,
            375,
            100,
            22
          ],
          "outlettype": [
            "",
            "bang"
          ],
          "text": "savedialog MIDI"
        }
      },
      {
        "box": {
          "id": "obj_msg_export",
          "maxclass": "message",
          "numinlets": 2,
          "numoutlets": 1,
          "patching_rect": [
            135,
            405,
            96,
            22
          ],
          "outlettype": [
            ""
          ],
          "text": "export_midi $1"
        }
      },
      {
        "box": {
          "id": "obj_btn_review",
          "maxclass": "live.text",
          "numinlets": 1,
          "numoutlets": 2,
          "patching_rect": [
            245,
            345,
            100,
            24
          ],
          "outlettype": [
            "",
            ""
          ],
          "presentation": 1,
          "presentation_rect": [
            220,
            160,
            100,
            24
          ],
          "mode": 0,
          "text": "Review Studio",
          "texton": "Review Studio"
        }
      },
      {
        "box": {
          "id": "obj_msg_review",
          "maxclass": "message",
          "numinlets": 2,
          "numoutlets": 1,
          "patching_rect": [
            245,
            375,
            95,
            22
          ],
          "outlettype": [
            ""
          ],
          "text": "open_review_ui"
        }
      },
      {
        "box": {
          "id": "obj_loadbang",
          "maxclass": "loadbang",
          "numinlets": 1,
          "numoutlets": 1,
          "patching_rect": [
            370,
            345,
            60,
            22
          ],
          "outlettype": [
            "bang"
          ]
        }
      },
      {
        "box": {
          "id": "obj_msg_health",
          "maxclass": "message",
          "numinlets": 2,
          "numoutlets": 1,
          "patching_rect": [
            370,
            375,
            110,
            22
          ],
          "outlettype": [
            ""
          ],
          "text": "script start, health"
        }
      },
      {
        "box": {
          "id": "obj_node",
          "maxclass": "node.script",
          "numinlets": 1,
          "numoutlets": 2,
          "patching_rect": [
            120,
            445,
            240,
            22
          ],
          "outlettype": [
            "",
            ""
          ],
          "text": "node.script ai_drum_bridge.js @autostart 1",
          "watch": 1
        }
      },
      {
        "box": {
          "id": "obj_route",
          "maxclass": "route",
          "numinlets": 1,
          "numoutlets": 6,
          "patching_rect": [
            120,
            480,
            320,
            22
          ],
          "outlettype": [
            "",
            "",
            "",
            "",
            "",
            ""
          ],
          "text": "route notes_payload status health summary review_url"
        }
      },
      {
        "box": {
          "id": "obj_js_lom",
          "maxclass": "js",
          "numinlets": 1,
          "numoutlets": 1,
          "patching_rect": [
            20,
            520,
            130,
            22
          ],
          "outlettype": [
            ""
          ],
          "text": "js live_midi_clip.js"
        }
      },
      {
        "box": {
          "id": "obj_unpack_status",
          "maxclass": "unpack",
          "numinlets": 1,
          "numoutlets": 3,
          "patching_rect": [
            170,
            520,
            90,
            22
          ],
          "outlettype": [
            "",
            "float",
            ""
          ],
          "text": "unpack s f s"
        }
      },
      {
        "box": {
          "id": "obj_set_state",
          "maxclass": "prepend",
          "numinlets": 1,
          "numoutlets": 1,
          "patching_rect": [
            170,
            555,
            75,
            22
          ],
          "outlettype": [
            ""
          ],
          "text": "prepend set"
        }
      },
      {
        "box": {
          "id": "obj_launchbrowser",
          "maxclass": "launchbrowser",
          "numinlets": 1,
          "numoutlets": 0,
          "patching_rect": [
            360,
            520,
            90,
            22
          ],
          "text": "launchbrowser"
        }
      }
    ],
    "lines": [
      {
        "patchline": {
          "source": [
            "obj_btn_file",
            0
          ],
          "destination": [
            "obj_opendialog",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "obj_opendialog",
            0
          ],
          "destination": [
            "obj_msg_setfile",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "obj_msg_setfile",
            0
          ],
          "destination": [
            "obj_node",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "obj_btn_analyze",
            0
          ],
          "destination": [
            "obj_msg_analyze",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "obj_msg_analyze",
            0
          ],
          "destination": [
            "obj_node",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "obj_bpm",
            0
          ],
          "destination": [
            "obj_msg_bpm",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "obj_msg_bpm",
            0
          ],
          "destination": [
            "obj_node",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "obj_ts_menu",
            1
          ],
          "destination": [
            "obj_msg_ts",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "obj_msg_ts",
            0
          ],
          "destination": [
            "obj_node",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "obj_sub_menu",
            1
          ],
          "destination": [
            "obj_msg_sub",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "obj_msg_sub",
            0
          ],
          "destination": [
            "obj_node",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "obj_strength_menu",
            1
          ],
          "destination": [
            "obj_msg_strength",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "obj_msg_strength",
            0
          ],
          "destination": [
            "obj_node",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "obj_btn_requant",
            0
          ],
          "destination": [
            "obj_msg_requant",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "obj_msg_requant",
            0
          ],
          "destination": [
            "obj_node",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "obj_sep_menu",
            1
          ],
          "destination": [
            "obj_msg_sep",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "obj_msg_sep",
            0
          ],
          "destination": [
            "obj_node",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "obj_ghost_tog",
            0
          ],
          "destination": [
            "obj_msg_ghost",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "obj_msg_ghost",
            0
          ],
          "destination": [
            "obj_node",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "obj_mode_tab",
            0
          ],
          "destination": [
            "obj_msg_mode",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "obj_msg_mode",
            0
          ],
          "destination": [
            "obj_node",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "obj_btn_insert",
            0
          ],
          "destination": [
            "obj_msg_insert",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "obj_msg_insert",
            0
          ],
          "destination": [
            "obj_node",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "obj_btn_export",
            0
          ],
          "destination": [
            "obj_savedialog",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "obj_savedialog",
            0
          ],
          "destination": [
            "obj_msg_export",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "obj_msg_export",
            0
          ],
          "destination": [
            "obj_node",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "obj_btn_review",
            0
          ],
          "destination": [
            "obj_msg_review",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "obj_msg_review",
            0
          ],
          "destination": [
            "obj_node",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "obj_loadbang",
            0
          ],
          "destination": [
            "obj_msg_health",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "obj_msg_health",
            0
          ],
          "destination": [
            "obj_node",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "obj_node",
            0
          ],
          "destination": [
            "obj_route",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "obj_route",
            0
          ],
          "destination": [
            "obj_js_lom",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "obj_route",
            1
          ],
          "destination": [
            "obj_unpack_status",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "obj_unpack_status",
            1
          ],
          "destination": [
            "obj_progress",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "obj_unpack_status",
            2
          ],
          "destination": [
            "obj_set_state",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "obj_set_state",
            0
          ],
          "destination": [
            "obj_state_lbl",
            0
          ]
        }
      },
      {
        "patchline": {
          "source": [
            "obj_route",
            4
          ],
          "destination": [
            "obj_launchbrowser",
            0
          ]
        }
      }
    ],
    "dependency_cache": [
      {
        "name": "ai_drum_bridge.js",
        "bootpath": ".",
        "type": "TEXT",
        "implicit": 1
      },
      {
        "name": "live_midi_clip.js",
        "bootpath": ".",
        "type": "TEXT",
        "implicit": 1
      }
    ],
    "autosave": 0
  }
}